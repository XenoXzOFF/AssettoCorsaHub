"""Mode simulation : l'interface complète, sans réseau ni vrai serveur.

Les fichiers sont créés dans le dossier de données de la simulation. Le
processus lancé est le script inoffensif fake_server.py.
"""

from __future__ import annotations

import sys
import zipfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from app.core.errors import DownloadError
from app.services.installer import EXECUTABLES, Installer
from app.services.releases import DOWNLOAD_PREFIX, Asset, Release, asset_name_for
from app.services.system_info import SystemInfo

EXTRA_CFG = """# Enable AI traffic
EnableAi: true
# Enable new CSP weather handling
EnableWeatherFx: false
# Port to control the server using Source RCON protocol. 0 to disable.
RconPort: 0
AiParams:
                # Soft player limit. 0 to disable.
                MaxPlayerCount: 0
                # Enable two way traffic
                TwoWayTraffic: false
                # Default maximum AI speed
                MaxSpeedKph: 80
                # Traffic density
                TrafficDensity: 1
"""


def simulated_system(system: SystemInfo) -> SystemInfo:
    """Remplace un système sans version officielle par Linux x64."""
    if system.os in EXECUTABLES and system.arch in ("x64", "arm64"):
        return system
    return replace(system, os="linux", arch="x64")


class SimulatedCatalog:
    """Deux versions fictives, clairement nommées."""

    def __init__(self, system: SystemInfo) -> None:
        name = asset_name_for(system.os, system.arch)
        self._releases = [
            Release(
                tag, False, "", "", (Asset(name, f"{DOWNLOAD_PREFIX}{tag}/{name}", 1024, None),)
            )
            for tag in ("v0.0.2-simulation", "v0.0.1-simulation")
        ]

    def latest_stable(self) -> Release:
        return self._releases[0]

    def list(self, limit: int = 30) -> list[Release]:
        return self._releases[:limit]

    def by_tag(self, tag: str) -> Release:
        for release in self._releases:
            if release.tag == tag:
                return release
        raise DownloadError("Cette version simulée n'existe pas.")


def simulated_installer(system: SystemInfo) -> Installer:
    """Installateur réel, alimenté par une petite archive créée sur place."""

    def download(_asset: Asset, destination: Path, progress: Callable[[int, int], None]) -> bool:
        with zipfile.ZipFile(destination, "w") as archive:
            archive.writestr(EXECUTABLES[system.os], "Fichier de simulation, non exécutable.")
            archive.writestr("cfg/extra_cfg.yml", EXTRA_CFG)
            for car in ("simulation_berline", "simulation_camion"):
                archive.writestr(f"content/cars/{car}/skins/bleu/ui_skin.json", "{}")
            archive.writestr("content/tracks/simulation_circuit/data/surfaces.ini", "")
        progress(1024, 1024)
        return False

    return Installer(system, download=download, verify=lambda _path: None, min_free=0)


def simulated_command(_path: Path) -> list[str]:
    return [sys.executable, str(Path(__file__).with_name("fake_server.py"))]
