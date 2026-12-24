"""Réglages de démarrage du panel : variables ASM_* et fichier .env."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read_env_file(path: Path) -> dict[str, str]:
    """Lit un fichier .env simple (CLE=valeur, commentaires avec #)."""
    if not path.is_file():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key, value = stripped.split("=", 1)
            values[key.strip()] = value.strip().strip("\"'")
    return values


def _flag(value: str) -> bool:
    return value.strip().lower() in ("1", "true", "yes", "oui", "on")


@dataclass(frozen=True)
class Settings:
    """Configuration immuable d'une instance du panel."""

    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 8420
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost")
    cookie_secure: bool = False
    simulation: bool = False
    max_upload_bytes: int = 2 * 1024**3
    # Défini par le lancement : « service » ou « supervisor », sinon None.
    updater: str | None = None


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    """Les variables d'environnement priment sur le fichier .env."""
    source = os.environ if environ is None else environ
    values = {**read_env_file(ROOT / ".env"), **source} if environ is None else dict(source)
    simulation = _flag(values.get("ASM_SIMULATION", "0"))
    default_dir = ROOT / "data" / ("simulation" if simulation else "panel")
    hosts = values.get("ASM_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    try:
        port = int(values.get("ASM_PORT", "8420"))
        upload = int(values.get("ASM_MAX_UPLOAD_MB", "2048"))
    except ValueError as exc:
        raise SystemExit("ASM_PORT et ASM_MAX_UPLOAD_MB doivent être des entiers.") from exc
    if not 1 <= port <= 65535 or upload < 1:
        raise SystemExit("ASM_PORT ou ASM_MAX_UPLOAD_MB est hors limites.")
    return Settings(
        data_dir=Path(values.get("ASM_DATA_DIR") or default_dir).expanduser().resolve(),
        host=values.get("ASM_HOST", "127.0.0.1"),
        port=port,
        allowed_hosts=tuple(host.strip() for host in hosts if host.strip()),
        cookie_secure=_flag(values.get("ASM_COOKIE_SECURE", "0")),
        simulation=simulation,
        max_upload_bytes=upload * 1024**2,
        updater=values.get("ASM_UPDATER") or None,
    )
