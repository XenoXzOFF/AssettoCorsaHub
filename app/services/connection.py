"""Diagnostic de connexion : pourquoi un joueur ne peut pas rejoindre le serveur.

AssettoServer note chaque tentative dans son journal. Une connexion qui échoue
sans laisser de trace n'est donc jamais arrivée jusqu'au serveur.
"""

from __future__ import annotations

import re
import shutil
import socket
from pathlib import Path

import httpx

from app.core.files import read_text
from app.services.ini import IniDocument
from app.services.logs import read_log

_LOBBY_CHECK = b"\xc8"
_ATTEMPT = re.compile(r"\] (.{1,80}?) \(\d+ - [^)]+\) is attempting to connect")
_CONNECTED = re.compile(r"\] (.{1,80}?) \(\d+, \d+ \(.+\)\) has connected")
_CHECKSUM = re.compile(r"\] (.{1,80}?) failed checksum for file (.+)")


def read_ports(root: Path) -> dict[str, int]:
    """Ports de jeu de server_cfg.ini, avec les valeurs par défaut du jeu."""
    path = root / "cfg" / "server_cfg.ini"
    document = IniDocument(read_text(path) if path.is_file() else "")
    ports = {}
    for name, default in (("tcp", 9600), ("udp", 9600), ("http", 8081)):
        value = (document.get("SERVER", f"{name.upper()}_PORT") or "").strip()
        ports[name] = int(value) if value.isdigit() and 0 < int(value) < 65536 else default
    return ports


def _tcp_answers(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
    except OSError:
        return False
    return True


def _udp_answers(port: int) -> bool:
    """Envoie la même question que le lobby ; seul AssettoServer y répond."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.settimeout(2)
        try:
            probe.connect(("127.0.0.1", port))
            probe.send(_LOBBY_CHECK)
            return probe.recv(16)[:1] == _LOBBY_CHECK
        except OSError:
            return False


def _http_answers(port: int) -> bool:
    try:
        return httpx.get(f"http://127.0.0.1:{port}/INFO", timeout=2, trust_env=False).is_success
    except httpx.HTTPError:
        return False


def last_attempt(lines: list[str]) -> dict | None:
    """Dernière tentative visible dans le journal et jusqu'où elle est allée."""
    found = None
    for line in lines:
        if match := _ATTEMPT.search(line):
            found = {"player": match[1], "result": "refused", "detail": ""}
        elif match := _CONNECTED.search(line):
            found = {"player": match[1], "result": "accepted", "detail": ""}
        elif match := _CHECKSUM.search(line):
            found = {"player": match[1], "result": "checksum", "detail": match[2].strip()}
    return found


def _firewall(ports: dict[str, int]) -> dict | None:
    """Pare-feu Linux actif et commandes qui ouvrent les ports du serveur."""
    rules = [f"{ports['tcp']}/tcp", f"{ports['udp']}/udp", f"{ports['http']}/tcp"]
    config = Path("/etc/ufw/ufw.conf")
    try:
        enabled = config.is_file() and "ENABLED=yes" in config.read_text("utf-8")
    except OSError:
        enabled = False
    if enabled:
        return {"name": "ufw", "commands": [f"ufw allow {rule}" for rule in rules]}
    if shutil.which("firewall-cmd") and Path("/run/firewalld").exists():
        commands = [f"firewall-cmd --permanent --add-port={rule}" for rule in rules]
        return {"name": "firewalld", "commands": [*commands, "firewall-cmd --reload"]}
    return None


def diagnose(root: Path, output: Path, *, running: bool) -> dict:
    """Contrôle les ports depuis la machine puis lit la dernière tentative."""
    ports = read_ports(root)
    checks = {"tcp": _tcp_answers, "udp": _udp_answers, "http": _http_answers}
    lines = [entry["text"] for entry in read_log(output, lines=5000)] if output.is_file() else []
    return {
        "running": running,
        "ports": [
            {"kind": kind, "port": ports[kind], "answers": running and check(ports[kind])}
            for kind, check in checks.items()
        ],
        "attempt": last_attempt(lines),
        "firewall": _firewall(ports),
    }
