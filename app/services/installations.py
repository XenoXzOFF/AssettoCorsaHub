"""Registre des installations AssettoServer connues du panel."""

from __future__ import annotations

import re
import shutil
import sqlite3
import time
from pathlib import Path

from app.core.database import Database, now
from app.core.errors import ConflictError, PanelError
from app.core.paths import validate_install_dir
from app.services.installer import find_executable, read_marker

_LOG_VERSION = re.compile(r"AssettoServer v?(\d+\.\d+[0-9A-Za-z.+-]*)")
# Version lue dans les journaux, gardée une minute : l'état en direct la demande souvent.
_read_versions: dict[Path, tuple[float, str | None]] = {}


class NotFoundError(PanelError):
    code = "not_found"
    status = 404


def detect_version(path: Path) -> str | None:
    """Version connue par le panel, sinon celle lue dans les derniers journaux."""
    if version := read_marker(path).get("version"):
        return str(version)
    read_at, known = _read_versions.get(path, (float("-inf"), None))
    if time.monotonic() - read_at > 60:
        known = _version_from_logs(path / "logs")
        if known:
            _read_versions[path] = (time.monotonic(), known)
    return known


def _version_from_logs(logs: Path) -> str | None:
    if not logs.is_dir():
        return None
    files = sorted(logs.glob("*.txt"), key=lambda f: f.stat().st_mtime, reverse=True)
    for file in files[:3]:
        with file.open(encoding="utf-8", errors="replace") as handle:
            found = _LOG_VERSION.findall(handle.read(1024 * 1024))
        if found:
            return found[-1]
    return None


def _clean_name(name: str) -> str:
    cleaned = " ".join(name.split())
    if not 1 <= len(cleaned) <= 60:
        raise PanelError("Le nom doit contenir entre 1 et 60 caractères.")
    return cleaned


class InstallationRegistry:
    """Ajout, modification et suppression des installations."""

    def __init__(self, database: Database) -> None:
        self._db = database

    @staticmethod
    def _describe(row: dict) -> dict:
        path = Path(row["path"])
        return {
            **row,
            "available": find_executable(path) is not None,
            "version": detect_version(path),
            "managed": bool(read_marker(path)),
        }

    def list(self) -> list[dict]:
        rows = self._db.rows("SELECT * FROM installations ORDER BY name COLLATE NOCASE")
        return [self._describe(row) for row in rows]

    def get(self, installation_id: int) -> dict:
        row = self._db.row("SELECT * FROM installations WHERE id = ?", installation_id)
        if row is None:
            raise NotFoundError("Installation introuvable.")
        return self._describe(row)

    def path(self, installation_id: int) -> Path:
        return Path(self.get(installation_id)["path"])

    def _checked_path(self, raw: str | Path) -> Path:
        path = validate_install_dir(raw)
        if find_executable(path) is None:
            raise PanelError("Aucun exécutable AssettoServer dans ce dossier.")
        return path

    def add(self, name: str, raw_path: str | Path) -> dict:
        """Enregistre un dossier contenant déjà AssettoServer."""
        path = self._checked_path(raw_path)
        try:
            installation_id = self._db.execute(
                "INSERT INTO installations (name, path, created_at) VALUES (?, ?, ?)",
                _clean_name(name),
                str(path),
                now(),
            )
        except sqlite3.IntegrityError as exc:
            raise ConflictError("Ce nom ou ce dossier est déjà enregistré.") from exc
        self._db.log_operation(installation_id, "installation_added", detail=str(path))
        return self.get(installation_id)

    def update(
        self, installation_id: int, *, name: str | None = None, path: str | None = None
    ) -> dict:
        """Renomme une installation ou indique son nouvel emplacement."""
        current = self.get(installation_id)
        new_name = current["name"] if name is None else _clean_name(name)
        new_path = current["path"] if path is None else str(self._checked_path(path))
        try:
            self._db.execute(
                "UPDATE installations SET name = ?, path = ? WHERE id = ?",
                new_name,
                new_path,
                installation_id,
            )
        except sqlite3.IntegrityError as exc:
            raise ConflictError("Ce nom ou ce dossier est déjà enregistré.") from exc
        return self.get(installation_id)

    def remove(self, installation_id: int, confirmation: str, *, delete_files: bool) -> None:
        """Retire une installation ; le nom exact doit être fourni."""
        current = self.get(installation_id)
        if confirmation != current["name"]:
            raise PanelError("Confirmation incorrecte : saisissez le nom de l'installation.")
        if delete_files:
            if not current["managed"]:
                raise ConflictError(
                    "Ce dossier n'a pas été créé par le panel : supprimez-le vous-même."
                )
            try:
                shutil.rmtree(validate_install_dir(current["path"]))
            except OSError as exc:
                raise PanelError(f"Suppression incomplète du dossier : {exc}") from exc
        self._db.execute("DELETE FROM installations WHERE id = ?", installation_id)
        self._db.log_operation(None, "installation_removed", detail=current["name"])
