"""Diagnostic de connexion : ports, réponses locales et journal."""

import socket
import threading

from app.services import connection

ATTEMPT = (
    "[21:00:00 INF] Alice (76561198000000001 - 203.0.113.5:50000) "
    "is attempting to connect (abarth500)"
)
ACCEPTED = "[21:00:01 INF] Alice (76561198000000001, 0 (abarth500-rouge)) has connected"
CHECKSUM = "[21:00:02 INF] Alice failed checksum for file content/cars/abarth500/data.acd"


def test_last_attempt_tells_how_far_the_player_went():
    assert connection.last_attempt(["[21:00:00 INF] Starting TCP server on port 9600"]) is None
    assert connection.last_attempt([ATTEMPT])["result"] == "refused"
    found = connection.last_attempt([ATTEMPT, ACCEPTED])
    assert found == {"player": "Alice", "result": "accepted", "detail": ""}
    found = connection.last_attempt([ATTEMPT, ACCEPTED, CHECKSUM])
    assert found["result"] == "checksum" and found["detail"].endswith("data.acd")


def test_ports_come_from_the_configuration(tmp_path):
    assert connection.read_ports(tmp_path) == {"tcp": 9600, "udp": 9600, "http": 8081}
    (tmp_path / "cfg").mkdir()
    text = "[SERVER]\nTCP_PORT=9700\nUDP_PORT=9701\nHTTP_PORT=x\n"
    (tmp_path / "cfg" / "server_cfg.ini").write_text(text, encoding="utf-8")
    assert connection.read_ports(tmp_path) == {"tcp": 9700, "udp": 9701, "http": 8081}


def test_udp_probe_uses_the_lobby_question():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
        server.bind(("127.0.0.1", 0))

        def answer():
            data, address = server.recvfrom(16)
            server.sendto(data + b"\x91\x1f", address)

        threading.Thread(target=answer, daemon=True).start()
        assert connection._udp_answers(server.getsockname()[1])


def test_stopped_server_is_not_probed(tmp_path):
    result = connection.diagnose(tmp_path, tmp_path / "absent.log", running=False)
    assert not any(port["answers"] for port in result["ports"])
    assert result["attempt"] is None
