"""Sauvegardes ZIP : création, liste, restauration et suppression."""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from app.core.errors import ArchiveError, InstallError, PanelError
from app.core.paths import normalize_relative
from app.services.archives import ArchiveLimits, extract_archive
from app.services.installations import NotFoundError, detect_version
from app.services.installer import MARKER, apply_files
from app.services.system_info import free_space

MANIFEST = "asm-manifest.json"
KINDS = ("manual", "auto", "pre_update", "pre_edit", "pre_restore")
SCOPES = ("config", "content", "program", "full")
# Portées contenant le programme ; « program » exclut seulement content/.
_WHOLE = ("program", "full")
# Les sauvegardes automatiques tournent ; les autres ne sont jamais purgées.
ROTATION = {"pre_edit": 30, "auto": 14}
_EXCLUDED = {"logs", "crash", "cache"}
_ID = re.compile(r"\d{8}-\d{6}-[a-z_]+-[0-9a-f]{6}")


def _collect(root: Path, scope: str) -> list[str]:
    """Fichiers à sauvegarder, sans suivre les liens symboliques."""
    found = []
    for folder, directories, files in os.walk(root, followlinks=False):
        relative = Path(folder).relative_to(root)
        top_level = relative == Path(".")
        if top_level:
            directories[:] = [
                name
                for name in directories
                if name.lower() not in _EXCLUDED and not name.startswith(".asm-")
            ]
            if scope == "program":
                directories[:] = [name for name in directories if name.lower() != "content"]
            elif scope != "full":
                wanted = {"cfg", "presets"} | ({"content"} if scope == "content" else set())
                directories[:] = [name for name in directories if name.lower() in wanted]
        for name in files:
            path = Path(folder) / name
            if path.is_symlink():
                continue
            # À la racine : listes de joueurs et message d'accueil seulement.
            if top_level and scope not in _WHOLE and path.suffix.lower() != ".txt":
                continue
            found.append(str(normalize_relative((relative / name).as_posix())))
    return sorted(found)


class BackupManager:
    """Une archive ZIP par sauvegarde, accompagnée de son manifeste."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def _folder(self, installation_id: int) -> Path:
        return self._directory / str(int(installation_id))

    def file(self, installation_id: int, backup_id: str) -> Path:
        """Chemin d'une sauvegarde existante."""
        path = self._folder(installation_id) / f"{backup_id}.zip"
        if not _ID.fullmatch(backup_id) or not path.is_file():
            raise NotFoundError("Sauvegarde introuvable.")
        return path

    def create(
        self, installation_id: int, root: Path, kind: str = "manual", scope: str = "config"
    ) -> dict:
        """Crée une nouvelle archive, sans jamais remplacer une existante."""
        if kind not in KINDS or scope not in SCOPES:
            raise PanelError("Type de sauvegarde inconnu.")
        files = _collect(root, scope)
        if not files:
            raise PanelError("Aucun fichier à sauvegarder dans cette installation.")
        folder = self._folder(installation_id)
        folder.mkdir(parents=True, exist_ok=True)
        size = sum((root / name).stat().st_size for name in files)
        if free_space(folder) < size + 50 * 1024**2:
            raise PanelError("Espace disque insuffisant pour créer la sauvegarde.")
        created = datetime.now(UTC)
        backup_id = f"{created:%Y%m%d-%H%M%S}-{kind}-{secrets.token_hex(3)}"
        manifest = {
            "id": backup_id,
            "created_at": created.isoformat(timespec="seconds"),
            "version": detect_version(root),
            "kind": kind,
            "scope": scope,
            "files": files,
        }
        target = folder / f"{backup_id}.zip"
        partial = target.with_suffix(".part")
        try:
            with zipfile.ZipFile(
                partial, "x", zipfile.ZIP_DEFLATED, strict_timestamps=False
            ) as archive:
                archive.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False))
                for name in files:
                    archive.write(root / name, name)
            partial.rename(target)
        except OSError as exc:
            raise PanelError(f"Sauvegarde impossible : {exc}") from exc
        finally:
            partial.unlink(missing_ok=True)
        self._rotate(installation_id, kind)
        return self.detail(installation_id, backup_id)

    def _rotate(self, installation_id: int, kind: str) -> None:
        if limit := ROTATION.get(kind):
            pattern = f"*-{kind}-*.zip"
            for old in sorted(self._folder(installation_id).glob(pattern), reverse=True)[limit:]:
                old.unlink(missing_ok=True)

    def detail(self, installation_id: int, backup_id: str) -> dict:
        """Manifeste complet, liste des fichiers comprise."""
        path = self.file(installation_id, backup_id)
        try:
            with zipfile.ZipFile(path) as archive:
                manifest = json.loads(archive.read(MANIFEST))
        except (zipfile.BadZipFile, KeyError, ValueError, OSError) as exc:
            raise ArchiveError("Cette sauvegarde est illisible.") from exc
        return {**manifest, "size": path.stat().st_size}

    def list(self, installation_id: int) -> list[dict]:
        """Sauvegardes de la plus récente à la plus ancienne."""
        result = []
        for path in sorted(self._folder(installation_id).glob("*.zip"), reverse=True):
            try:
                entry = self.detail(installation_id, path.stem)
            except PanelError:
                continue
            entry["file_count"] = len(entry.pop("files"))
            result.append(entry)
        return result

    def restore(self, installation_id: int, backup_id: str, root: Path) -> int:
        """Remet les fichiers en place après avoir sauvegardé l'état actuel.

        Les fichiers absents de la sauvegarde ne sont pas supprimés.
        """
        archive = self.file(installation_id, backup_id)
        scope = self.detail(installation_id, backup_id)["scope"]
        limits = ArchiveLimits(max_files=500_000, max_bytes=max(1, free_space(root)))
        workdir = Path(tempfile.mkdtemp(prefix=".asm-", dir=root))
        try:
            staging = workdir / "staging"
            names = extract_archive(archive, staging, limits=limits)
            files = [name for name in names if name != MANIFEST]
            if _collect(root, scope):
                self.create(installation_id, root, "pre_restore", scope)
            if scope not in _WHOLE and MARKER in files:
                raise ArchiveError("Contenu inattendu dans la sauvegarde.")
            return apply_files(staging, root, files, [], workdir / "rollback")
        except InstallError:
            raise
        except OSError as exc:
            raise PanelError(f"Restauration impossible : {exc}") from exc
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    def delete(self, installation_id: int, backup_id: str) -> None:
        self.file(installation_id, backup_id).unlink()
