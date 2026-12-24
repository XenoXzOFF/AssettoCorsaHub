"""Accès aux trois fichiers de configuration, avec sauvegarde préalable."""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Callable
from pathlib import Path

from app.core.errors import ConflictError, PanelError
from app.core.files import atomic_write, read_text
from app.services.backups import BackupManager
from app.services.ini import validate_ini
from app.services.installations import NotFoundError
from app.services.yaml_config import validate_yaml

VALIDATORS: dict[str, Callable[[str], None]] = {
    "server_cfg.ini": validate_ini,
    "entry_list.ini": validate_ini,
    "extra_cfg.yml": validate_yaml,
}
MAX_SIZE = 2 * 1024**2


def revision(text: str) -> str:
    """Empreinte permettant de détecter une modification concurrente."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


class ConfigFiles:
    """Lecture, validation et écriture des fichiers du dossier cfg."""

    def __init__(self, backups: BackupManager) -> None:
        self._backups = backups
        self._lock = threading.Lock()

    @staticmethod
    def _path(root: Path, name: str) -> Path:
        if name not in VALIDATORS:
            raise NotFoundError("Fichier de configuration inconnu.")
        return root / "cfg" / name

    def read(self, root: Path, name: str) -> tuple[str, str]:
        """Renvoie le contenu et sa révision."""
        path = self._path(root, name)
        if not path.is_file():
            hint = (
                " AssettoServer le crée à son premier démarrage."
                if name == "extra_cfg.yml"
                else ""
            )
            raise NotFoundError(f"Le fichier cfg/{name} n'existe pas.{hint}")
        text = read_text(path)
        return text, revision(text)

    def edit(
        self,
        installation_id: int,
        root: Path,
        name: str,
        expected: str,
        change: Callable[[str], str],
    ) -> str:
        """Applique une modification et renvoie la nouvelle révision.

        Rien n'est écrit si le résultat est invalide, si le fichier a changé
        depuis sa lecture ou si la sauvegarde échoue.
        """
        with self._lock:
            text, current = self.read(root, name)
            if expected != current:
                raise ConflictError("Le fichier a été modifié entre-temps : rechargez la page.")
            updated = change(text)
            if len(updated.encode("utf-8")) > MAX_SIZE:
                raise PanelError("Le fichier de configuration est trop volumineux.")
            VALIDATORS[name](updated)
            if updated != text:
                self._backups.create(installation_id, root, "pre_edit")
                atomic_write(self._path(root, name), updated)
            return revision(updated)
