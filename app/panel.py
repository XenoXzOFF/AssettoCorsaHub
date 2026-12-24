"""Assemblage des services et opérations qui en combinent plusieurs."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.core.config import Settings
from app.core.database import Database
from app.core.errors import ConflictError, PanelError
from app.core.paths import validate_install_dir
from app.services.auth import AuthService
from app.services.backups import BackupManager
from app.services.config_files import ConfigFiles
from app.services.installations import InstallationRegistry
from app.services.installer import Installer, InstallMode, Progress
from app.services.jobs import JobManager
from app.services.processes import ProcessManager, default_command
from app.services.releases import ReleaseCatalog
from app.services.simulation import (
    SimulatedCatalog,
    simulated_command,
    simulated_installer,
    simulated_system,
)
from app.services.system_info import detect_system

logger = logging.getLogger("asm.panel")


def _comparable(version: str | None) -> str:
    return (version or "").removeprefix("v").split("+")[0]


class Panel:
    """Point d'accès unique aux services, partagé par toutes les routes."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.db = Database(settings.data_dir / "panel.db")
        self.auth = AuthService(self.db)
        self.installations = InstallationRegistry(self.db)
        self.backups = BackupManager(settings.data_dir / "backups")
        self.configs = ConfigFiles(self.backups)
        self.jobs = JobManager()
        self.system = detect_system()
        command = default_command
        if settings.simulation:
            self.system = simulated_system(self.system)
            self.catalog = SimulatedCatalog(self.system)
            self.installer = simulated_installer(self.system)
            command = simulated_command
        else:
            self.catalog = ReleaseCatalog()
            self.installer = Installer(self.system)
        self.processes = ProcessManager(self.db, settings.data_dir / "run", command)
        self._stop = threading.Event()
        if settings.simulation and not self.installations.list():
            self._seed_simulation()

    def _seed_simulation(self) -> None:
        target = self.settings.data_dir / "serveur-simulation"
        if not target.exists():
            self.installer.run(target, self.catalog.by_tag("v0.0.1-simulation"))
        self.installations.add("Serveur de simulation", target)

    # --- Installation et mise à jour -------------------------------------

    def install_new(self, name: str, raw_path: str, tag: str | None) -> str:
        """Lance une nouvelle installation en arrière-plan."""
        path = validate_install_dir(raw_path)
        if any(item["name"] == name for item in self.installations.list()):
            raise ConflictError("Ce nom est déjà utilisé.")

        def work(progress: Callable[[Progress], None]) -> dict:
            release = self.catalog.by_tag(tag) if tag else self.catalog.latest_stable()
            result = self.installer.run(path, release, on_progress=progress)
            return {**asdict(result), "installation": self.installations.add(name, path)}

        return self.jobs.start(path, "install", work)

    def change_version(self, installation_id: int, mode: InstallMode, tag: str | None) -> str:
        """Met à jour, répare ou réinstalle, après une sauvegarde obligatoire."""
        installation = self.installations.get(installation_id)
        path = Path(installation["path"])
        if mode is InstallMode.REPAIR and not tag:
            tag = installation["version"] if installation["managed"] else None
            if not tag:
                raise PanelError("Version inconnue : choisissez la version à réparer.")

        def work(progress: Callable[[Progress], None]) -> dict:
            try:
                release = self.catalog.by_tag(tag) if tag else self.catalog.latest_stable()
                result = self.installer.run(
                    path,
                    release,
                    mode,
                    backup=lambda root: self.backups.create(
                        installation_id, root, "pre_update", "program"
                    ),
                    is_running=lambda root: self.processes.is_running(installation_id, root),
                    on_progress=progress,
                )
            except PanelError as exc:
                self.db.log_operation(installation_id, mode.value, "error", exc.message)
                raise
            self.db.log_operation(installation_id, mode.value, detail=result.version)
            return asdict(result)

        return self.jobs.start(path, mode.value, work)

    def check_update(self, installation_id: int) -> dict:
        """Compare la version installée à la dernière version stable."""
        current = self.installations.get(installation_id)["version"]
        latest = self.catalog.latest_stable().tag
        return {
            "current": current,
            "latest": latest,
            # Une version différente n'est pas forcément plus ancienne (préversion).
            "different": _comparable(current) != _comparable(latest),
        }

    # --- Serveur ----------------------------------------------------------

    def start_server(self, installation_id: int) -> None:
        path = self.installations.path(installation_id)
        with self.jobs.reserve(path):
            self.processes.start(installation_id, path)

    def stop_server(self, installation_id: int) -> bool:
        path = self.installations.path(installation_id)
        with self.jobs.reserve(path):
            return self.processes.stop(installation_id, path)

    def restart_server(self, installation_id: int) -> None:
        path = self.installations.path(installation_id)
        with self.jobs.reserve(path):
            if self.processes.is_running(installation_id, path):
                self.processes.stop(installation_id, path)
            self.processes.start(installation_id, path)

    def require_stopped(self, installation_id: int, path: Path) -> None:
        if self.processes.is_running(installation_id, path):
            raise ConflictError("Arrêtez d'abord le serveur.")

    # --- Sauvegardes automatiques ----------------------------------------

    @staticmethod
    def _auto_key(installation_id: int) -> str:
        return f"installation:{installation_id}:auto_backup_hours"

    def auto_backup_hours(self, installation_id: int) -> int:
        return int(self.db.get_setting(self._auto_key(installation_id), "24"))

    def set_auto_backup_hours(self, installation_id: int, hours: int) -> None:
        self.installations.get(installation_id)
        self.db.set_setting(self._auto_key(installation_id), str(hours))

    def run_due_backups(self) -> int:
        """Crée les sauvegardes automatiques arrivées à échéance."""
        created = 0
        for item in self.installations.list():
            hours = self.auto_backup_hours(item["id"])
            if not hours or not item["available"]:
                continue
            limit = datetime.now(UTC) - timedelta(hours=hours)
            recent = [b for b in self.backups.list(item["id"]) if b["kind"] == "auto"]
            if recent and datetime.fromisoformat(recent[0]["created_at"]) > limit:
                continue
            try:
                path = Path(item["path"])
                with self.jobs.reserve(path):
                    self.backups.create(item["id"], path, "auto")
                created += 1
            except (PanelError, OSError) as exc:
                logger.warning("Sauvegarde automatique impossible (%s) : %s", item["name"], exc)
        return created

    def start_scheduler(self) -> None:
        def loop() -> None:
            while not self._stop.wait(300):
                try:
                    self.run_due_backups()
                except Exception:
                    logger.exception("Échec du planificateur de sauvegardes")

        threading.Thread(target=loop, daemon=True, name="backups").start()

    def close(self) -> None:
        """Arrête le planificateur ; les serveurs de jeu continuent."""
        self._stop.set()
