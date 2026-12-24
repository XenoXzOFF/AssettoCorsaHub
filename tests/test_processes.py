"""Registre des installations et cycle de vie d'un faux serveur."""

import sys
import time

import pytest

from app.core.database import Database
from app.core.errors import ConflictError, PanelError
from app.services.installations import InstallationRegistry, detect_version
from app.services.processes import ProcessManager

FAKE_SERVER = """
import signal, sys, time
stop = lambda *_: sys.exit(0)
signal.signal(signal.SIGTERM, stop)
if hasattr(signal, "SIGBREAK"):
    signal.signal(signal.SIGBREAK, stop)
print("pret", flush=True)
while True:
    time.sleep(0.05)
"""


@pytest.fixture
def server(tmp_path):
    """Base, dossier d'installation et identifiant enregistrés."""
    path = tmp_path / "serveur"
    path.mkdir()
    (path / "AssettoServer.exe").write_text("factice")
    database = Database(tmp_path / "panel.db")
    installation = InstallationRegistry(database).add("Test", path)
    return database, path, installation["id"], tmp_path / "run"


def manager_for(server, code: str) -> ProcessManager:
    return ProcessManager(server[0], server[3], command=lambda _path: [sys.executable, "-c", code])


def wait_until(condition, timeout=15):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "délai dépassé"
        time.sleep(0.05)


def test_start_and_stop(server):
    database, path, ident, _ = server
    manager = manager_for(server, FAKE_SERVER)
    manager.start(ident, path)
    try:
        wait_until(lambda: b"pret" in manager.output_path(ident).read_bytes())
        assert manager.status(ident, path)["state"] == "running"
        with pytest.raises(ConflictError, match="déjà démarré"):
            manager.start(ident, path)
    finally:
        manager.stop(ident, path)
    assert manager.status(ident, path)["state"] == "stopped"
    assert database.operations(ident)[0]["action"] == "server_stop"
    with pytest.raises(ConflictError):
        manager.stop(ident, path)


def test_crash_is_reported_with_exit_code(server):
    database, path, ident, _ = server
    manager = manager_for(server, "import sys; sys.exit(78)")
    manager.start(ident, path)
    wait_until(lambda: manager.status(ident, path)["state"] == "error")
    assert manager.status(ident, path)["exit_code"] == 78
    assert database.operations(ident)[0]["action"] == "server_crash"


def test_running_server_is_found_after_panel_restart(server):
    _, path, ident, _ = server
    first = manager_for(server, FAKE_SERVER)
    pid = first.start(ident, path)
    second = manager_for(server, FAKE_SERVER)
    try:
        assert second.status(ident, path)["pid"] == pid
    finally:
        second.stop(ident, path)
    assert second.status(ident, path)["state"] == "stopped"


def test_registry_rules(server, tmp_path):
    registry = InstallationRegistry(server[0])
    ident = server[2]
    with pytest.raises(ConflictError):
        registry.add("Autre", server[1])
    empty = tmp_path / "vide"
    empty.mkdir()
    with pytest.raises(PanelError, match="exécutable"):
        registry.add("Vide", empty)
    assert registry.update(ident, name="Nouveau")["name"] == "Nouveau"
    with pytest.raises(PanelError, match="Confirmation"):
        registry.remove(ident, "Test", delete_files=False)
    with pytest.raises(ConflictError, match="créé par le panel"):
        registry.remove(ident, "Nouveau", delete_files=True)
    registry.remove(ident, "Nouveau", delete_files=False)
    assert registry.list() == [] and server[1].exists()


def test_version_is_read_from_logs(tmp_path):
    (tmp_path / "logs").mkdir()
    assert detect_version(tmp_path) is None
    (tmp_path / "logs/log-1.txt").write_text("[INF] AssettoServer 0.0.54+abc\n")
    assert detect_version(tmp_path) == "0.0.54+abc"
