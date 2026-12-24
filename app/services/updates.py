"""Mises à jour du panel : recherche, sauvegarde préalable et déclenchement."""

from __future__ import annotations

import json
import logging
import shutil
import sqlite3
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from app.core.errors import ConflictError, PanelError
from app.core.files import atomic_write
from app.services.panel_releases import PanelCatalog, PanelRelease, choose, number, refusal
from app.updater import UpdateError, Updater

logger = logging.getLogger("asm.updates")
CHECK_SECONDS = 30 * 60
KEPT_BACKUPS = 10
AVAILABLE = ("service", "supervisor")
UNAVAILABLE = (
    "Relancez scripts/install.sh, ou lancez le panel avec start.sh ou start.ps1, "
    "pour activer les mises à jour depuis cette page."
)
SIMULATION = "Le mode simulation ne modifie pas le programme."


class UpdateService:
    """Le panel ne remplace jamais ses fichiers pendant qu'il tourne."""

    def __init__(
        self,
        version: str,
        data_dir: Path,
        mode: str | None,
        *,
        catalog: PanelCatalog | None = None,
        updater: Updater | None = None,
        busy: Callable[[], bool] = lambda: False,
        backup_servers: Callable[[], None] = lambda: None,
    ) -> None:
        self.version = version
        self.mode = mode
        # Demande au programme principal de quitter pour appliquer la version.
        self.request_restart: Callable[[], None] = lambda: None
        self._data = data_dir
        self._folder = data_dir / "panel-backups"
        self._catalog = catalog
        self._updater = updater or Updater()
        self._busy = busy
        self._backup_servers = backup_servers
        self._lock = threading.Lock()
        self._releases: list[PanelRelease] = []
        self._checked_at: str | None = None
        self._error: str | None = None
        self._last_check: float | None = None
        self._pending: dict | None = None

    # --- Recherche ---------------------------------------------------------

    def check(self, force: bool = False) -> None:
        """Interroge GitHub ; au plus une fois par minute, même à la demande."""
        if self._catalog is None:
            return
        delay = 60 if force else CHECK_SECONDS
        if self._last_check is not None and time.monotonic() - self._last_check < delay:
            return
        self._last_check = time.monotonic()
        try:
            self._releases = self._catalog.list()
            self._error = None
        except PanelError as exc:
            self._error = exc.message
        self._checked_at = datetime.now(UTC).isoformat(timespec="seconds")

    def _latest(self) -> str | None:
        """Version plus récente que celle installée, si elle existe."""
        for release in self._releases:
            if release.asset and number(release.tag) > number(self.version):
                return release.tag
        return None

    # --- État --------------------------------------------------------------

    def _set_pending(self, tag: str, state: str, percent: int, message: str) -> None:
        with self._lock:
            self._pending = {
                "state": state,
                "tag": tag,
                "percent": percent,
                "message": message,
                "at": time.time(),
            }

    def job(self) -> dict | None:
        """Progression en cours ou résultat de la dernière mise à jour."""
        status = self._updater.status()
        with self._lock:
            pending = self._pending
            if pending is None:
                return status
            if status and status["at"] >= pending["at"]:
                self._pending = None
                return status
            waiting = self.mode == "service" and pending["state"] == "running"
            if waiting and time.time() - pending["at"] > 90:
                self._updater.request_file.unlink(missing_ok=True)
                message = "Le service de mise à jour ne répond pas : relancez install.sh."
                pending = {**pending, "state": "error", "percent": 100, "message": message}
                self._pending = pending
            return pending

    def state(self) -> dict:
        """Résumé envoyé en direct à toutes les pages."""
        return {
            "current": f"v{self.version}",
            "latest": self._latest(),
            "checked_at": self._checked_at,
            "error": self._error,
            "job": self.job(),
        }

    def details(self) -> dict:
        """Contenu de la page de mise à jour."""
        current = f"v{self.version}"
        versions = []
        for release in self._releases:
            reason = refusal(self._releases, current, release.tag)
            if release.asset is None:
                reason = "archive sans somme de contrôle"
            versions.append(
                {
                    "tag": release.tag,
                    "published_at": release.published_at,
                    "notes": release.notes,
                    "page_url": release.page_url,
                    "older": number(release.tag) < number(self.version),
                    "installed": release.tag == current,
                    "refusal": reason,
                }
            )
        available = self.mode in AVAILABLE
        reason = SIMULATION if self.mode == "simulation" else UNAVAILABLE
        return {
            **self.state(),
            "available": available,
            "reason": None if available else reason,
            "versions": versions,
            "backups": self.backups(),
        }

    # --- Sauvegarde --------------------------------------------------------

    def backup(self) -> str:
        """Copie la base et les réglages du panel avant tout changement."""
        name = f"{datetime.now(UTC):%Y%m%d-%H%M%S}-v{self.version}"
        target = self._folder / name
        target.mkdir(parents=True, exist_ok=True)
        target.chmod(0o700)
        source = sqlite3.connect(self._data / "panel.db")
        copy = sqlite3.connect(target / "panel.db")
        try:
            source.backup(copy)
        finally:
            copy.close()
            source.close()
        settings = self._updater.root / ".env"
        if settings.is_file():
            shutil.copyfile(settings, target / "env.txt")
        for old in sorted(self._folder.iterdir(), reverse=True)[KEPT_BACKUPS:]:
            shutil.rmtree(old, ignore_errors=True)
        return name

    def backups(self) -> list[dict]:
        if not self._folder.is_dir():
            return []
        found = []
        for folder in sorted(self._folder.iterdir(), reverse=True):
            created = datetime.strptime(folder.name[:15], "%Y%m%d-%H%M%S").replace(tzinfo=UTC)
            found.append(
                {
                    "name": folder.name,
                    "version": folder.name[16:],
                    "created_at": created.isoformat(),
                    "size": sum(item.stat().st_size for item in folder.iterdir()),
                }
            )
        return found

    # --- Déclenchement -----------------------------------------------------

    def start(self, tag: str) -> None:
        """Sauvegarde puis confie l'installation au service ou au superviseur."""
        if self.mode not in AVAILABLE:
            raise ConflictError(SIMULATION if self.mode == "simulation" else UNAVAILABLE)
        if tag == f"v{self.version}":
            raise ConflictError("Cette version est déjà installée.")
        choose(self._releases, self.version, tag)
        if self._busy():
            raise ConflictError("Attendez la fin de l'opération en cours sur un serveur.")
        if (self.job() or {}).get("state") == "running":
            raise ConflictError("Une mise à jour est déjà en cours.")
        self._set_pending(tag, "running", 3, "Sauvegarde du panel et des configurations")
        threading.Thread(target=self._run, args=(tag,), daemon=True, name="panel-update").start()

    def _run(self, tag: str) -> None:
        try:
            self.backup()
            self._backup_servers()
            if self.mode == "service":
                self._set_pending(tag, "running", 8, "Sauvegarde terminée")
                atomic_write(self._updater.request_file, json.dumps({"tag": tag}))
                return
            self._updater.prepare(tag, self._catalog)
            self.request_restart()
        except (PanelError, UpdateError, OSError, sqlite3.Error) as exc:
            logger.error("Mise à jour refusée : %s", exc)
            self._set_pending(tag, "error", 100, str(exc))
        except Exception:
            logger.exception("Échec inattendu de la mise à jour")
            self._set_pending(tag, "error", 100, "Erreur inattendue : voir les logs du panel.")
