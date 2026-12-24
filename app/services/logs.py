"""Lecture des journaux d'AssettoServer."""

from __future__ import annotations

import re
from pathlib import Path

from app.services.installations import NotFoundError

MAX_READ = 4 * 1024**2
OUTPUT = "sortie-panel"
_LEVEL = re.compile(r"\[(?:[\d:.]+ )?(VRB|DBG|INF|WRN|ERR|FTL)\]")
_NAMES = {
    "VRB": "DEBUG",
    "DBG": "DEBUG",
    "INF": "INFO",
    "WRN": "WARNING",
    "ERR": "ERROR",
    "FTL": "ERROR",
}


def list_logs(root: Path, output: Path) -> list[dict]:
    """Journaux disponibles, du plus récent au plus ancien."""
    folder = root / "logs"
    files = [f for f in folder.glob("*.txt") if f.is_file()] if folder.is_dir() else []
    files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    result = [{"name": f.name, "size": f.stat().st_size} for f in files]
    if output.is_file():
        result.insert(0, {"name": OUTPUT, "size": output.stat().st_size})
    return result


def log_path(root: Path, output: Path, name: str) -> Path:
    """Chemin d'un journal choisi dans la liste, jamais construit librement."""
    if name not in {entry["name"] for entry in list_logs(root, output)}:
        raise NotFoundError("Journal introuvable.")
    return output if name == OUTPUT else root / "logs" / name


def read_log(path: Path, *, lines: int = 300, level: str = "", search: str = "") -> list[dict]:
    """Dernières lignes correspondant aux filtres.

    Une ligne sans niveau, par exemple une trace d'erreur, garde le niveau de
    la ligne précédente.
    """
    with path.open("rb") as handle:
        size = handle.seek(0, 2)
        handle.seek(max(0, size - MAX_READ))
        content = handle.read().decode("utf-8", errors="replace").splitlines()
    if size > MAX_READ:
        content = content[1:]
    entries = []
    current = "INFO"
    for text in content:
        if match := _LEVEL.search(text[:80]):
            current = _NAMES[match[1]]
        if level and current != level:
            continue
        if search and search.lower() not in text.lower():
            continue
        entries.append({"level": current, "text": text})
    return entries[-lines:]
