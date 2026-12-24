"""État complet du panel, calculé une fois pour tous les navigateurs ouverts."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from app import __version__
from app.core.errors import PanelError
from app.services import overview

if TYPE_CHECKING:
    from app.panel import Panel

CACHE_SECONDS = 1.4


def _stamp(paths: Iterable[Path]) -> str:
    """Empreinte des dates et tailles, sans lire le contenu des fichiers."""
    digest = hashlib.sha256()
    for path in sorted(paths):
        try:
            stat = path.stat()
        except OSError:
            continue
        digest.update(f"{path.name}|{stat.st_mtime_ns}|{stat.st_size}\n".encode())
    return digest.hexdigest()[:12]


def _children(folder: Path) -> list[Path]:
    try:
        return [folder, *folder.iterdir()]
    except OSError:
        return []


class LiveState:
    """Un thème change d'empreinte quand la page correspondante doit être relue."""

    def __init__(self, panel: Panel) -> None:
        self._panel = panel
        self._lock = threading.Lock()
        self._servers: list[dict] = []
        self._computed = 0.0

    def server(self, item: dict) -> dict:
        """État d'une installation : processus, joueurs et configuration."""
        panel = self._panel
        root = Path(item["path"])
        simulation = panel.settings.simulation
        process = panel.processes.status(item["id"], root)
        running = process["state"] == "running"
        info = overview.describe(root, running=running and not simulation)
        if running and not simulation and info["live"] is None and process["uptime"] < 60:
            # Le processus existe, mais son API HTTP ne répond pas encore.
            process["state"] = "starting"
        return {
            "id": item["id"],
            "name": item["name"],
            "available": item["available"],
            "version": item["version"],
            "process": process,
            "server": info,
        }

    def servers(self) -> list[dict]:
        with self._lock:
            if time.monotonic() - self._computed > CACHE_SECONDS:
                found = []
                for item in self._panel.installations.list():
                    try:
                        found.append(self.server(item))
                    except (PanelError, OSError):
                        # Une configuration illisible ne masque pas les autres serveurs.
                        found.append({"id": item["id"], "name": item["name"], "unreadable": True})
                self._servers = found
                self._computed = time.monotonic()
            return self._servers

    def refresh(self) -> None:
        """Oublie le cache après une action, pour l'afficher aussitôt."""
        self._computed = 0.0

    def topics(self, installation_id: int | None) -> dict[str, str]:
        panel = self._panel
        rows = panel.db.rows("SELECT id, name, path FROM installations ORDER BY id")
        settings = panel.db.rows("SELECT * FROM settings WHERE key LIKE 'installation:%'")
        latest = panel.db.row("SELECT MAX(id) AS id FROM operations") or {}
        text = json.dumps([rows, settings, panel.downloads.settings()])
        topics = {
            "installations": hashlib.sha256(text.encode()).hexdigest()[:12],
            "operations": str(latest.get("id") or 0),
            "panel_backups": _stamp(_children(panel.settings.data_dir / "panel-backups")),
        }
        root = next((Path(row["path"]) for row in rows if row["id"] == installation_id), None)
        if root is None:
            return topics
        config, links = root / "cfg", root / "cfg" / "cm_content" / "content.json"
        content = [
            child for kind in ("cars", "tracks") for child in _children(root / "content" / kind)
        ]
        backups = panel.settings.data_dir / "backups" / str(installation_id)
        logs = root / "logs"
        return {
            **topics,
            "config": _stamp([*config.glob("*.ini"), *config.glob("*.yml"), links]),
            "lists": _stamp(root.glob("*.txt")),
            "content": _stamp(content),
            "backups": _stamp(backups.glob("*.zip")),
            # Le nom suffit : le contenu des journaux est suivi par la console.
            "logs": ",".join(sorted(path.name for path in logs.glob("*.txt")))[-400:],
        }

    def snapshot(self, installation_id: int | None = None) -> dict:
        return {
            "version": __version__,
            "update": self._panel.updates.state(),
            "jobs": self._panel.jobs.active(),
            "servers": self.servers(),
            "topics": self.topics(installation_id),
        }
