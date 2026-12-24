"""Joueurs connectés et listes d'accès d'AssettoServer."""

from __future__ import annotations

import re
from pathlib import Path

import httpx

from app.core.errors import ConflictError, PanelError
from app.core.files import atomic_write, read_text
from app.services.installations import NotFoundError

# Fichiers de la racine du serveur, relus par AssettoServer dès qu'ils changent.
LISTS = {"admins": "admins.txt", "whitelist": "whitelist.txt", "blacklist": "blacklist.txt"}
_STEAM_ID = re.compile(r"7656\d{13}")


def connected(http_port: str | None) -> list[dict]:
    """Joueurs présents, avec leur numéro d'emplacement dans entry_list.ini."""
    if not http_port or not http_port.isdigit():
        return []
    try:
        url = f"http://127.0.0.1:{http_port}/JSON%7C0"
        response = httpx.get(url, timeout=2, trust_env=False)
        response.raise_for_status()
        cars = response.json()["Cars"]
        return [
            {"slot": slot, "name": car.get("DriverName") or "?", "car": car.get("Model") or ""}
            for slot, car in enumerate(cars)
            if car.get("IsConnected")
        ]
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return []


def command(action: str, players: list[dict], slot: int, name: str, reason: str) -> str:
    """Commande d'exclusion, après contrôle que l'emplacement n'a pas changé."""
    if action not in ("kick", "ban"):
        raise PanelError("Action inconnue.")
    if not any(player["slot"] == slot and player["name"] == name for player in players):
        raise ConflictError("Ce joueur n'est plus connecté.")
    reason = " ".join(reason.split())
    return f"{action} {slot} {reason}".strip()


def read_list(root: Path, name: str) -> list[str]:
    if name not in LISTS:
        raise NotFoundError("Liste inconnue.")
    path = root / LISTS[name]
    lines = read_text(path).splitlines() if path.is_file() else []
    return [line.strip() for line in lines if _STEAM_ID.fullmatch(line.strip())]


def write_list(root: Path, name: str, ids: list[str]) -> None:
    """Remplace une liste ; chaque ligne est un SteamID64."""
    read_list(root, name)
    cleaned = list(dict.fromkeys(value.strip() for value in ids if value.strip()))
    for value in cleaned:
        if not _STEAM_ID.fullmatch(value):
            raise PanelError(f"SteamID64 invalide : {value[:40]}")
    atomic_write(root / LISTS[name], "".join(f"{value}\n" for value in cleaned))
