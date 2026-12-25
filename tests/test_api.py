"""API complète en mode simulation : authentification, serveur, fichiers."""

import io
import re
import socket
import struct
import threading
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, load_settings
from app.main import create_app
from app.services import rcon
from app.services.connection import read_ports
from app.services.logs import read_log

PASSWORD = "mot-de-passe-de-test"


@pytest.fixture
def client(tmp_path):
    app = create_app(Settings(data_dir=tmp_path / "data", simulation=True))
    app.state.panel.auth.set_password(PASSWORD)
    with TestClient(app, base_url="http://localhost") as test_client:
        yield test_client


@pytest.fixture
def admin(client):
    response = client.post("/api/login", json={"password": PASSWORD})
    assert response.status_code == 200
    client.headers["x-csrf-token"] = response.json()["csrf"]
    return client


def base_url(admin) -> str:
    return f"/api/installations/{admin.get('/api/installations').json()[0]['id']}"


def test_every_api_route_requires_a_session(client):
    public = {"/api/session", "/api/login", "/api/health"}
    public |= {"/api/setup", "/api/setup/check"}
    checked = 0
    for path in client.app.openapi()["paths"]:
        if path in public:
            continue
        url = path.replace("{installation_id}", "1").replace("{kind}", "cars")
        url = url.replace("{name}", "server_cfg.ini")
        for method in client.app.openapi()["paths"][path]:
            response = client.request(method, url, json={})
            assert response.status_code == 401, f"{method} {path}"
            checked += 1
    assert checked > 30


def test_login_cookie_csrf_and_logout(client):
    response = client.post("/api/login", json={"password": PASSWORD})
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert client.post("/api/logout").json()["error"]["code"] == "csrf"
    headers = {"x-csrf-token": response.json()["csrf"]}
    assert client.post("/api/logout", headers=headers).status_code == 200
    assert client.get("/api/system").status_code == 401


def test_login_attempts_are_limited(client):
    codes = [client.post("/api/login", json={"password": "x"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_password_change_closes_sessions(admin):
    body = {"current": PASSWORD, "new": "un-autre-mot-de-passe"}
    assert admin.post("/api/password", json={**body, "new": "court"}).status_code == 400
    assert admin.post("/api/password", json=body).status_code == 200
    assert admin.get("/api/system").status_code == 401


def test_unknown_host_is_rejected(client):
    assert client.get("/api/session", headers={"host": "pirate.example"}).status_code == 400


def test_server_lifecycle_in_simulation(admin):
    base = base_url(admin)
    assert admin.post(f"{base}/start").status_code == 200
    try:
        assert admin.get(f"{base}/status").json()["process"]["state"] == "running"
        assert admin.post(f"{base}/start").status_code == 409
        deadline = time.monotonic() + 10
        lines = []
        while not lines and time.monotonic() < deadline:
            lines = admin.get(f"{base}/logs/sortie-panel").json()
        assert "SIMULATION" in lines[0]["text"]
    finally:
        admin.post(f"{base}/stop")
    assert admin.get(f"{base}/status").json()["process"]["state"] == "stopped"


def wait_job(admin, job_id):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        job = admin.get(f"/api/jobs/{job_id}").json()
        if job["state"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("tâche trop longue")


def test_install_then_update(admin, tmp_path):
    body = {
        "name": "Second",
        "path": str(tmp_path / "second"),
        "version": "v0.0.1-simulation",
    }
    job = wait_job(admin, admin.post("/api/installations/install", json=body).json()["job"])
    assert job["state"] == "done", job
    base = f"/api/installations/{job['result']['installation']['id']}"
    assert admin.get(f"{base}/update-check").json()["different"] is True
    started = admin.post(f"{base}/version", json={"mode": "update"}).json()["job"]
    assert wait_job(admin, started)["result"]["version"] == "v0.0.2-simulation"
    assert admin.get(f"{base}/backups").json()[0]["kind"] == "pre_update"


def test_forms_and_traffic(admin):
    base = base_url(admin)
    form = admin.get(f"{base}/forms/extra").json()
    body = {"revision": form["revision"], "changes": {"AiParams.TwoWayTraffic": True}}
    assert admin.patch(f"{base}/forms/extra", json=body).status_code == 200
    assert admin.patch(f"{base}/forms/extra", json=body).status_code == 409
    cars = admin.get(f"{base}/traffic").json()
    body = {
        "revision": cars["revision"],
        "action": "update",
        "ids": [car["id"] for car in cars["cars"]],
        "values": {"AI": "fixed"},
    }
    assert admin.post(f"{base}/traffic", json=body).status_code == 200
    assert admin.get(f"{base}/status").json()["server"]["ai_cars"] == 2


def test_raw_yaml_error_gives_line(admin):
    base = base_url(admin)
    revision = admin.get(f"{base}/config/extra_cfg.yml").json()["revision"]
    body = {"revision": revision, "text": "A: 1\nA: 2\n"}
    response = admin.put(f"{base}/config/extra_cfg.yml", json=body)
    assert response.status_code == 422
    assert "Ligne 2" in response.json()["error"]["message"]


def make_zip(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in files:
            archive.writestr(name, "x")
    return buffer.getvalue()


def test_content_import_and_delete(admin):
    base = base_url(admin)
    archive = make_zip(["pack/content/cars/ma_voiture/skins/rouge/a.txt"])
    assert admin.put(f"{base}/content/cars", content=archive).json()["items"] == ["ma_voiture"]
    assert admin.put(f"{base}/content/cars", content=archive).status_code == 409
    assert admin.put(f"{base}/content/cars?overwrite=true", content=archive).status_code == 200
    for bad in ("../x/a.txt", "voiture/a.exe"):
        assert admin.put(f"{base}/content/cars", content=make_zip([bad])).status_code == 400
    url = f"{base}/content/cars/ma_voiture/delete"
    assert admin.post(url, json={}).status_code == 422
    assert admin.post(url, json={"confirm": True}).status_code == 200


def test_browse_stays_inside_installation(admin):
    base = base_url(admin)
    names = [entry["name"] for entry in admin.get(f"{base}/browse").json()]
    assert "cfg" in names
    assert admin.get(f"{base}/browse", params={"path": "../.."}).status_code == 400


def test_automatic_backup_runs_once(admin):
    panel = admin.app.state.panel
    assert panel.run_due_backups() == 1
    assert panel.run_due_backups() == 0


def test_job_stream_ends(admin, tmp_path):
    body = {"name": "Flux", "path": str(tmp_path / "flux")}
    job = admin.post("/api/installations/install", json=body).json()["job"]
    assert '"state": "done"' in admin.get(f"/api/jobs/{job}/events").text


def test_settings_are_read_from_environment(tmp_path):
    settings = load_settings({"ASM_DATA_DIR": str(tmp_path), "ASM_PORT": "9000"})
    assert settings.port == 9000 and settings.host == "127.0.0.1"
    with pytest.raises(SystemExit):
        load_settings({"ASM_PORT": "abc"})


def test_log_filters(tmp_path):
    log = tmp_path / "log.txt"
    log.write_text("[21:00:00 INF] a\n[21:00:01 ERR] b\n   at trace\n[21:00:02 INF] c\n")
    assert [e["text"] for e in read_log(log, level="ERROR")] == ["[21:00:01 ERR] b", "   at trace"]
    assert len(read_log(log, search="C")) == 2


def test_rcon_protocol():
    listener = socket.create_server(("127.0.0.1", 0))

    received = []

    def packet(request_id, kind, body):
        payload = struct.pack("<ii", request_id, kind) + body + b"\x00"
        return struct.pack("<i", len(payload)) + payload

    def serve():
        for expected in (b"secret", b"faux"):
            connection, _ = listener.accept()
            with connection:
                accepted = b"secret" in connection.recv(1024)
                connection.sendall(packet(1 if accepted else -1, 2, b""))
                if accepted and expected == b"secret":
                    received.append(connection.recv(1024))
                    connection.sendall(packet(2, 0, b"bonjour"))
                    time.sleep(0.6)

    threading.Thread(target=serve, daemon=True).start()
    port = listener.getsockname()[1]
    with listener:
        assert rcon.execute(port, "secret", "/help") == "bonjour"
        # AssettoServer refuse en RCON le « / » utilisé dans le tchat.
        assert b"help" in received[0] and b"/help" not in received[0]
        with pytest.raises(rcon.RconError, match="refusé"):
            rcon.execute(port, "faux", "/help")


def test_first_launch_creates_the_only_account(tmp_path):
    app = create_app(Settings(data_dir=tmp_path / "data", simulation=True))
    panel = app.state.panel
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/api/session").json()["configured"] is False
        body = {"code": "AAAA-BBBB-CCCC", "name": "Alice", "password": PASSWORD}
        assert client.post("/api/setup", json=body).status_code == 401
        body["code"] = panel.setup.code().lower().replace("-", " ")
        assert client.post("/api/setup/check", json={"code": body["code"]}).json()["os_label"]
        assert client.post("/api/setup", json={**body, "password": "court"}).status_code == 400
        assert panel.auth.name() is None
        assert client.post("/api/setup", json=body).status_code == 200
        assert client.get("/api/session").json()["authenticated"] is True
        assert client.post("/api/setup", json=body).status_code == 409
        assert client.post("/api/setup/check", json={"code": body["code"]}).status_code == 409
        wrong = {"name": "Bob", "password": PASSWORD}
        assert client.post("/api/login", json=wrong).status_code == 401
        assert client.post("/api/login", json={**wrong, "name": "alice"}).status_code == 200


def test_setup_code_attempts_are_limited(tmp_path):
    app = create_app(Settings(data_dir=tmp_path / "data", simulation=True))
    with TestClient(app, base_url="http://localhost") as client:
        codes = [client.post("/api/setup/check", json={"code": "x"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_new_servers_get_their_own_ports(admin, tmp_path):
    panel = admin.app.state.panel
    ids = []
    for name in ("un", "deux"):
        body = {"name": name, "path": str(tmp_path / name)}
        job = admin.post("/api/installations/install", json=body).json()["job"]
        ids.append(wait_job(admin, job)["result"]["installation"]["id"])
    first, second = (read_ports(panel.installations.path(i)) for i in ids)
    assert not set(first.values()) & set(second.values())
    # Un conflit créé à la main est refusé au démarrage, avec le nom du serveur.
    config = panel.installations.path(ids[1]) / "cfg" / "server_cfg.ini"
    source = panel.installations.path(ids[0]) / "cfg" / "server_cfg.ini"
    config.write_text(source.read_text("utf-8"), encoding="utf-8")
    try:
        assert admin.post(f"/api/installations/{ids[0]}/start").status_code == 200
        refused = admin.post(f"/api/installations/{ids[1]}/start")
        assert refused.status_code == 409 and "« un »" in refused.json()["error"]["message"]
    finally:
        admin.post(f"/api/installations/{ids[0]}/stop")


def test_interface_only_calls_existing_routes(admin):
    """Une route retirée du serveur mais encore appelée casserait une page."""
    routes = [re.sub(r"\{\w+\}", "X", path) for path in admin.app.openapi()["paths"]]
    folder = Path(__file__).resolve().parents[1] / "app" / "static" / "js"
    checked = 0
    for script in folder.glob("*.js"):
        text = script.read_text("utf-8")
        # Chemin d'un journal, construit avant l'appel dans la page des logs.
        text = text.replace("`${file}", "`${base}/logs/X")
        for call in re.findall(r"(?:api|stream|downloadUrl)\([`\"]([^`\"]+)[`\"]", text):
            path = re.sub(r"\$\{(context\.)?base\}", "/installations/X", call.split("?")[0])
            path = "/api" + re.sub(r"\$\{(?:[^{}]|\{[^}]*\})*\}", "X", path)
            pattern = re.escape(path).replace("X", "[^/]+")
            known = any(
                re.fullmatch(pattern, route) or re.fullmatch(route.replace("X", "[^/]+"), path)
                for route in routes
            )
            assert known, f"{script.name} : {path}"
            checked += 1
    assert checked > 30
