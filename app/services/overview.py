"""Synthèse d'un serveur pour le tableau de bord."""

from __future__ import annotations

import shutil
from pathlib import Path

import httpx

from app.core.files import read_text
from app.services.ini import IniDocument
from app.services.traffic import list_cars
from app.services.yaml_config import YamlError, list_options


def _read(root: Path, name: str) -> str:
    path = root / "cfg" / name
    return read_text(path) if path.is_file() else ""


def rcon_settings(root: Path) -> tuple[int, str]:
    """Port RCON (0 si désactivé) et mot de passe administrateur."""
    try:
        options = {item["path"]: item["value"] for item in list_options(_read(root, "extra_cfg.yml"))}
        port = int(options.get("RconPort") or 0)
    except (YamlError, ValueError):
        port = 0
    password = IniDocument(_read(root, "server_cfg.ini")).get("SERVER", "ADMIN_PASSWORD") or ""
    return port, password


def fetch_live(port: str | None) -> dict | None:
    """Interroge l'API HTTP d'AssettoServer, ou None si elle ne répond pas."""
    if not port or not port.isdigit():
        return None
    try:
        url = f"http://127.0.0.1:{port}/api/details"
        response = httpx.get(url, timeout=1.5, trust_env=False)
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return {
        "players": data.get("clients"),
        "weather": data.get("currentWeatherId"),
        "ambient": data.get("ambientTemperature"),
        "road": data.get("roadTemperature"),
        "public_ip": data.get("ip"),
    }


def describe(root: Path, *, running: bool) -> dict:
    """Informations lues dans la configuration, complétées en direct."""
    document = IniDocument(_read(root, "server_cfg.ini"))
    cars = [car for car in list_cars(_read(root, "entry_list.ini")) if car["enabled"]]

    def value(key: str, section: str = "SERVER") -> str | None:
        return document.get(section, key)

    return {
        "name": value("NAME"),
        "track": value("TRACK"),
        "layout": value("CONFIG_TRACK"),
        "udp_port": value("UDP_PORT"),
        "tcp_port": value("TCP_PORT"),
        "http_port": value("HTTP_PORT"),
        "max_clients": value("MAX_CLIENTS"),
        "weather": value("GRAPHICS", "WEATHER_0"),
        "cars": len(cars),
        "ai_cars": sum(car["ai"] != "none" for car in cars),
        "disk_free": shutil.disk_usage(root).free if root.is_dir() else None,
        "live": fetch_live(value("HTTP_PORT")) if running else None,
    }
