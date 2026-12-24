"""Détection du système hôte et de ses capacités, sans rien supposer."""

from __future__ import annotations

import os
import platform
import shutil
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

_ARCHITECTURES = {
    "amd64": "x64",
    "x86_64": "x64",
    "x64": "x64",
    "arm64": "arm64",
    "aarch64": "arm64",
}
_SYSTEMS = {"Windows": "windows", "Linux": "linux", "Darwin": "macos"}
_TOOLS = ("systemctl", "launchctl", "docker", "git")


@dataclass(frozen=True)
class SystemInfo:
    """Photographie du système hôte."""

    os: str
    arch: str
    os_label: str
    python: str
    service_manager: str | None
    is_admin: bool
    tools: dict[str, bool] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def normalize_arch(machine: str) -> str:
    """Ramène les noms d'architecture à x64, arm64 ou au nom brut."""
    return _ARCHITECTURES.get(machine.lower(), machine.lower() or "inconnue")


def detect_service_manager(os_name: str) -> str | None:
    """Renvoie le gestionnaire de services réellement utilisable."""
    if os_name == "linux":
        # Ce dossier n'existe que si systemd est le processus d'initialisation.
        active = Path("/run/systemd/system").is_dir()
        return "systemd" if active and shutil.which("systemctl") else None
    if os_name == "macos":
        return "launchd" if shutil.which("launchctl") else None
    return "windows" if os_name == "windows" else None


def _is_admin() -> bool:
    if os.name == "nt":
        import ctypes

        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError):
            return False
    return os.geteuid() == 0


def _linux_label() -> str:
    try:
        return platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
    except OSError:
        return "Linux"


def detect_system() -> SystemInfo:
    """Analyse le système courant."""
    os_name = _SYSTEMS.get(platform.system(), platform.system().lower() or "inconnu")
    is_admin = _is_admin()
    warnings: list[str] = []
    if is_admin:
        warnings.append(
            "Le panel tourne avec des privilèges administrateur : utilisez un compte ordinaire."
        )
    if os_name == "linux":
        label = _linux_label()
        if platform.libc_ver()[0] != "glibc":
            warnings.append(
                "glibc n'a pas été détectée : les binaires officiels peuvent ne pas démarrer."
            )
    elif os_name == "macos":
        label = f"macOS {platform.mac_ver()[0]}"
    else:
        label = f"{platform.system()} {platform.release()}"
    return SystemInfo(
        os=os_name,
        arch=normalize_arch(platform.machine()),
        os_label=label,
        python=".".join(map(str, sys.version_info[:3])),
        service_manager=detect_service_manager(os_name),
        is_admin=is_admin,
        tools={tool: shutil.which(tool) is not None for tool in _TOOLS},
        warnings=warnings,
    )


def free_space(path: Path) -> int:
    """Espace libre du disque qui contiendra ce chemin, même s'il n'existe pas."""
    current = path
    while not current.exists():
        if current.parent == current:
            break
        current = current.parent
    return shutil.disk_usage(current).free
