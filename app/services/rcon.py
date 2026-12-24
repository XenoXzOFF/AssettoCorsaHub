"""Client Source RCON, l'interface de commande officielle d'AssettoServer.

Elle n'est active que si RconPort est différent de 0 dans extra_cfg.yml.
Le mot de passe est ADMIN_PASSWORD de server_cfg.ini.
"""

from __future__ import annotations

import socket
import struct

from app.core.errors import PanelError

_AUTH = 3
_EXEC = 2
_AUTH_RESPONSE = 2
_MAX_PACKET = 64 * 1024


class RconError(PanelError):
    code = "rcon_failed"
    status = 502


def _send(connection: socket.socket, request_id: int, kind: int, body: str) -> None:
    payload = struct.pack("<ii", request_id, kind) + body.encode("utf-8") + b"\x00\x00"
    connection.sendall(struct.pack("<i", len(payload)) + payload)


def _read_exact(connection: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        chunk = connection.recv(size - len(data))
        if not chunk:
            raise RconError("Le serveur a fermé la connexion RCON.")
        data += chunk
    return data


def _receive(connection: socket.socket) -> tuple[int, int, str]:
    size = struct.unpack("<i", _read_exact(connection, 4))[0]
    if not 8 <= size <= _MAX_PACKET:
        raise RconError("Réponse RCON invalide.")
    payload = _read_exact(connection, size)
    request_id, kind = struct.unpack("<ii", payload[:8])
    return request_id, kind, payload[8:].rstrip(b"\x00").decode("utf-8", errors="replace")


def execute(port: int, password: str, command: str, timeout: float = 5) -> str:
    """Envoie une commande au serveur local et renvoie sa réponse."""
    # Le « / » du tchat n'existe pas en RCON : AssettoServer refuserait la commande.
    command = command.strip().removeprefix("/")
    if not command or len(command) > 500 or any(ord(char) < 32 for char in command):
        raise PanelError("Commande vide, trop longue ou contenant un caractère interdit.")
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as connection:
            _send(connection, 1, _AUTH, password)
            request_id, kind, _ = _receive(connection)
            if request_id != 1 or kind != _AUTH_RESPONSE:
                raise RconError("Mot de passe RCON refusé : redémarrez le serveur.")
            _send(connection, 2, _EXEC, command)
            return _collect(connection)
    except OSError as exc:
        raise RconError(f"Connexion RCON impossible : {exc}") from exc


def _collect(connection: socket.socket) -> str:
    """Rassemble les réponses jusqu'à un court silence du serveur."""
    parts: list[str] = []
    connection.settimeout(2)
    while len(parts) < 200:
        try:
            parts.append(_receive(connection)[2])
        except TimeoutError:
            break
        connection.settimeout(0.3)
    return "\n".join(parts)
