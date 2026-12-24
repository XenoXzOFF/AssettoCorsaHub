"""Assemblage des services et opérations qui en combinent plusieurs."""

from __future__ import annotations

import logging
import secrets
import shutil
import socket
import threading
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app import __version__
from app.core.config import Settings
from app.core.database import Database
from app.core.errors import ConflictError, PanelError, UnsupportedPlatformError
from app.core.files import atomic_write, read_text
from app.core.paths import validate_install_dir
from app.services import connection, overview, players, rcon
from app.services.auth import AuthService
from app.services.backups import BackupManager
from app.services.config_files import ConfigFiles
from app.services.downloads import Downloads
from app.services.ini import IniDocument
from app.services.installations import InstallationRegistry
from app.services.installer import Installer, InstallMode, Progress
from app.services.jobs import JobManager
from app.services.live import LiveState
from app.services.panel_releases import PanelCatalog
from app.services.processes import ProcessManager, default_command
from app.services.releases import ReleaseCatalog, asset_name_for
from app.services.setup import SetupService
from app.services.simulation import (
    SimulatedCatalog,
    simulated_command,
    simulated_installer,
    simulated_system,
)
from app.services.system_info import detect_system
from app.services.updates import UpdateService
from app.services.yaml_config import update_options

logger = logging.getLogger("asm.panel")


def _comparable(version: str | None) -> str:
    return (version or "").removeprefix("v").split("+")[0]


def _is_free(port: int) -> bool:
    """Teste sur toutes les interfaces, comme AssettoServer."""
    try:
        socket.create_server(("", port)).close()
    except OSError:
        return False
    return True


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
        self.setup = SetupService(self.auth, settings.data_dir / "setup-code.txt")
        self.downloads = Downloads(self.db, settings.data_dir / "downloads")
        self.updates = UpdateService(
            __version__,
            settings.data_dir,
            "simulation" if settings.simulation else settings.updater,
            catalog=None if settings.simulation else PanelCatalog(),
            busy=self.jobs.busy,
            backup_servers=self.backup_configs,
        )
        self.live = LiveState(self)
        self._stop = threading.Event()
        if settings.simulation and not self.installations.list():
            self._seed_simulation()

    def _seed_simulation(self) -> None:
        target = self.settings.data_dir / "serveur-simulation"
        if not target.exists():
            self.installer.run(target, self.catalog.by_tag("v0.0.1-simulation"))
        self.installations.add("Serveur de simulation", target)

    def describe_system(self) -> dict:
        """Résultat de la détection, avec l'archive officielle correspondante."""
        info = self.system.to_dict()
        try:
            info["asset"] = asset_name_for(self.system.os, self.system.arch)
            info["unsupported_reason"] = None
        except UnsupportedPlatformError as exc:
            info["asset"] = None
            info["unsupported_reason"] = exc.message
        usage = shutil.disk_usage(self.settings.data_dir)
        info["disk"] = {"free": usage.free, "total": usage.total}
        info["suggested_path"] = str(self._free_folder())
        return info

    def _free_folder(self) -> Path:
        """Premier dossier libre, pour enchaîner l'installation de plusieurs serveurs."""
        base = self.settings.data_dir / "servers"
        if not (base / "assettoserver").exists():
            return base / "assettoserver"
        number = next(n for n in range(2, 10_000) if not (base / f"assettoserver-{n}").exists())
        return base / f"assettoserver-{number}"

    # --- Installation et mise à jour -------------------------------------

    def install_new(self, name: str, raw_path: str, tag: str | None) -> str:
        """Lance une nouvelle installation en arrière-plan."""
        path = validate_install_dir(raw_path)
        if any(item["name"] == name for item in self.installations.list()):
            raise ConflictError("Ce nom est déjà utilisé.")

        def work(progress: Callable[[Progress], None]) -> dict:
            release = self.catalog.by_tag(tag) if tag else self.catalog.latest_stable()
            result = self.installer.run(path, release, on_progress=progress)
            self._assign_ports(path)
            return {**asdict(result), "installation": self.installations.add(name, path)}

        return self.jobs.start(path, "install", work, name)

    def _assign_ports(self, path: Path) -> None:
        """Donne au nouveau serveur des ports qu'aucun autre n'utilise."""
        others = [connection.read_ports(Path(i["path"])) for i in self.installations.list()]
        used = {port for ports in others for port in ports.values()}
        game = next(p for p in range(9600, 65535) if p not in used and _is_free(p))
        http = next(p for p in range(8081, 65535) if p not in used | {game} and _is_free(p))
        config = path / "cfg" / "server_cfg.ini"
        document = IniDocument(read_text(config))
        for key, port in (("UDP_PORT", game), ("TCP_PORT", game), ("HTTP_PORT", http)):
            document.set("SERVER", key, str(port))
        atomic_write(config, str(document))

    def _refuse_port_conflict(self, installation_id: int, path: Path) -> None:
        """Deux serveurs actifs ne peuvent pas partager un port."""
        mine = connection.read_ports(path)
        for other in self.installations.list():
            root = Path(other["path"])
            if other["id"] == installation_id or not self.processes.is_running(other["id"], root):
                continue
            theirs = connection.read_ports(root)
            shared = {mine["tcp"], mine["http"]} & {theirs["tcp"], theirs["http"]}
            shared |= {mine["udp"]} & {theirs["udp"]}
            if shared:
                ports = ", ".join(map(str, sorted(shared)))
                raise ConflictError(f"Port déjà utilisé par « {other['name']} » : {ports}.")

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

        return self.jobs.start(path, mode.value, work, installation["name"])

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
            self._refuse_port_conflict(installation_id, path)
            self.processes.start(installation_id, path)
        self.live.refresh()

    def stop_server(self, installation_id: int) -> bool:
        path = self.installations.path(installation_id)
        with self.jobs.reserve(path):
            graceful = self.processes.stop(installation_id, path)
        self.live.refresh()
        return graceful

    def restart_server(self, installation_id: int) -> None:
        path = self.installations.path(installation_id)
        with self.jobs.reserve(path):
            if self.processes.is_running(installation_id, path):
                self.processes.stop(installation_id, path)
            self._refuse_port_conflict(installation_id, path)
            self.processes.start(installation_id, path)
        self.live.refresh()

    def require_stopped(self, installation_id: int, path: Path) -> None:
        if self.processes.is_running(installation_id, path):
            raise ConflictError("Arrêtez d'abord le serveur.")

        # --- Console et joueurs --------------------------------------------------

    def command(self, installation_id: int, root: Path, text: str) -> str:
        """Envoie une commande RCON au serveur démarré."""
        port, password = overview.rcon_settings(root)
        if not port or not password:
            raise ConflictError("Console inactive : activez-la depuis la page Console.")
        if self.settings.simulation or not self.processes.is_running(installation_id, root):
            raise ConflictError("Aucun serveur AssettoServer réel n'est démarré.")
        answer = rcon.execute(port, password, text)
        # La commande peut contenir un secret : seul son premier mot est conservé.
        name = text.strip().removeprefix("/").split()[0]
        self.db.log_operation(installation_id, "console", detail=name)
        return answer

    def enable_console(self, installation_id: int, root: Path) -> int:
        """Choisit un port RCON libre et, au besoin, un mot de passe administrateur."""
        with self.jobs.reserve(root):
            text, revision = self.configs.read(root, "server_cfg.ini")
            current = IniDocument(text).get("SERVER", "ADMIN_PASSWORD") or ""
            if len(current) < 8:

                def secure(source: str) -> str:
                    document = IniDocument(source)
                    document.set("SERVER", "ADMIN_PASSWORD", secrets.token_urlsafe(18))
                    return str(document)

                self.configs.edit(installation_id, root, "server_cfg.ini", revision, secure)
            port, _password = overview.rcon_settings(root)
            if not port:
                used = {
                    overview.rcon_settings(Path(item["path"]))[0]
                    for item in self.installations.list()
                }
                port = next(p for p in range(9700, 65535) if p not in used and _is_free(p))
                _text, revision = self.configs.read(root, "extra_cfg.yml")
                self.configs.edit(
                    installation_id,
                    root,
                    "extra_cfg.yml",
                    revision,
                    lambda source: update_options(source, {"RconPort": port}),
                )
        self.db.log_operation(installation_id, "console_enabled")
        return port

    def players(self, installation_id: int, root: Path) -> list[dict]:
        if self.settings.simulation or not self.processes.is_running(installation_id, root):
            return []
        return players.connected(overview.describe(root, running=False)["http_port"])

    def exclude(self, installation_id: int, root: Path, action: str, **target) -> str:
        """Exclut ou bannit un joueur encore présent à son emplacement."""
        connected = self.players(installation_id, root)
        return self.command(installation_id, root, players.command(action, connected, **target))

        # --- Téléchargements ----------------------------------------------------

    def publish_downloads(self, installation_id: int, root: Path, wanted: dict) -> str:
        def work(progress: Callable[[Progress], None]) -> dict:
            result = self.downloads.publish(
                installation_id,
                root,
                wanted,
                lambda: self.backups.create(installation_id, root, "pre_edit"),
                progress,
            )
            detail = f"{result['links']} lien(s), {result['hosted']} fichier(s)"
            self.db.log_operation(installation_id, "downloads_published", detail=detail)
            return result

        label = self.installations.get(installation_id)["name"]
        return self.jobs.start(root, "publish", work, label)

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

    def backup_configs(self) -> None:
        """Sauvegarde les configurations avant une mise à jour du panel."""
        for item in self.installations.list():
            if item["available"]:
                path = Path(item["path"])
                with self.jobs.reserve(path):
                    self.backups.create(item["id"], path, "pre_update")

    def start_scheduler(self) -> None:
        """Lance les sauvegardes, la recherche de versions et l'hébergement."""
        self.downloads.start()

        def watch_releases() -> None:
            while True:
                try:
                    self.updates.check()
                except Exception:
                    logger.exception("Échec de la recherche de versions")
                if self._stop.wait(60):
                    return

        threading.Thread(target=watch_releases, daemon=True, name="releases").start()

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
        self.downloads.host.stop()
