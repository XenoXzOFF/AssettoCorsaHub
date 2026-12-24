"""Mise à jour du panel : catalogue, blocage, remplacement et retour arrière."""

import hashlib
import io
import json
import time
import zipfile

import httpx
import pytest

from app.core.errors import ConflictError, DownloadError
from app.services.auth import AuthService
from app.services.panel_releases import (
    DOWNLOAD_PREFIX,
    PanelCatalog,
    PanelRelease,
    choose,
    parse_release,
    refusal,
    rollback_block,
)
from app.services.updates import UpdateService
from app.updater import UpdateError, Updater, take_request


def release(tag, blocked=None, asset=True):
    return PanelRelease(tag, "", "", "", object() if asset else None, blocked)


def program(root, version, marker, requirements="a==1\n"):
    """Petit dossier de programme, suffisant pour les étapes de remplacement."""
    for name, text in {
        "app/__main__.py": marker,
        "app/updater.py": "",
        "requirements.txt": requirements,
        "VERSION": f"{version}\n",
    }.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def archive_of(folder, version, **changes):
    program(folder, version, "nouveau", **changes)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path in folder.rglob("*"):
            if path.is_file():
                archive.write(path, f"assettoserver-manager-{version}/{path.relative_to(folder)}")
    return buffer.getvalue()


def github(data, version="0.2.0", digest=None, notes=""):
    """Faux GitHub, qui publie une archive et sa somme de contrôle."""
    name = f"assettoserver-manager-{version}.zip"
    url = f"{DOWNLOAD_PREFIX}v{version}/{name}"
    item = {
        "tag_name": f"v{version}",
        "body": notes,
        "assets": [
            {
                "name": name,
                "browser_download_url": url,
                "size": len(data),
                "digest": f"sha256:{digest or hashlib.sha256(data).hexdigest()}",
            }
        ],
    }

    def answer(request):
        if request.url.host == "api.github.com":
            return httpx.Response(200, json=[item, {"tag_name": "v0.3.0-beta", "prerelease": True}])
        return httpx.Response(200, content=data)

    return httpx.Client(transport=httpx.MockTransport(answer))


class LocalCatalog(PanelCatalog):
    """Télécharge depuis le faux GitHub au lieu du réseau."""

    def __init__(self, client):
        super().__init__(client)
        self.client = client

    def download(self, chosen, target, progress):
        from app.services.downloader import download_asset

        download_asset(chosen.asset, target, progress, self.client, prefix=DOWNLOAD_PREFIX)


@pytest.fixture
def installed(tmp_path):
    root = program(tmp_path / "panel", "0.1.0", "ancien")
    (root / "data").mkdir()
    (root / "data" / "panel.db").write_text("précieux", encoding="utf-8")
    return Updater(root)


def prepared(updater, tmp_path, **changes):
    data = archive_of(tmp_path / "source", "0.2.0", **changes)
    updater.prepare("v0.2.0", LocalCatalog(github(data)))
    return updater


def test_notes_can_block_going_back():
    assert rollback_block("Nouveautés\n\nRetour arrière : bloqué – base convertie") == (
        "base convertie"
    )
    assert rollback_block("Le retour arrière reste possible.") is None
    releases = [release("v0.3.0"), release("v0.2.0", "base convertie"), release("v0.1.0")]
    assert "v0.2.0" in refusal(releases, "0.3.0", "v0.1.0")
    assert refusal(releases, "0.3.0", "v0.2.0") is None
    assert refusal(releases, "0.1.0", "v0.3.0") is None
    with pytest.raises(ConflictError):
        choose(releases, "0.3.0", "v0.1.0")
    with pytest.raises(DownloadError):
        choose(releases, "0.3.0", "v9.9.9")


def test_release_without_checksum_is_not_installable():
    name = "assettoserver-manager-0.2.0.zip"
    asset = {"name": name, "browser_download_url": f"{DOWNLOAD_PREFIX}v0.2.0/{name}", "size": 1}
    assert parse_release({"tag_name": "v0.2.0", "assets": [asset]}).asset is None
    foreign = {**asset, "digest": "sha256:aa", "browser_download_url": f"https://x.example/{name}"}
    assert parse_release({"tag_name": "v0.2.0", "assets": [foreign]}).asset is None
    assert parse_release({"tag_name": "v0.2.0", "draft": True}) is None


def test_update_replaces_program_and_keeps_data(installed, tmp_path):
    prepared(installed, tmp_path)
    assert installed.version() == "0.1.0"
    restarts = []
    seen = []

    def healthy(version):
        seen.append(version)
        return True

    assert installed.apply(lambda: restarts.append(1), healthy)
    assert (installed.root / "app" / "__main__.py").read_text("utf-8") == "nouveau"
    assert (installed.root / "data" / "panel.db").read_text("utf-8") == "précieux"
    assert seen == ["0.2.0"] and len(restarts) == 1
    assert installed.status()["state"] == "done"


def test_update_is_undone_when_the_new_version_does_not_answer(installed, tmp_path):
    prepared(installed, tmp_path)
    restarts = []
    assert not installed.apply(lambda: restarts.append(1), lambda _version: False)
    assert installed.version() == "0.1.0"
    assert (installed.root / "app" / "__main__.py").read_text("utf-8") == "ancien"
    assert len(restarts) == 2
    assert installed.status()["state"] == "error"


def test_update_is_undone_when_dependencies_fail(installed, tmp_path, monkeypatch):
    prepared(installed, tmp_path, requirements="a==2\n")
    calls = []

    def install():
        calls.append(installed._requirements())
        if len(calls) == 1:
            raise UpdateError("pip a échoué.")

    monkeypatch.setattr(installed, "_install_requirements", install)
    assert not installed.apply(lambda: None, lambda _version: True)
    assert calls == ["a==2\n", "a==1\n"]
    assert installed.version() == "0.1.0"


def test_bad_archives_change_nothing(installed, tmp_path):
    data = archive_of(tmp_path / "source", "0.2.0")
    with pytest.raises(DownloadError, match="SHA-256"):
        installed.prepare("v0.2.0", LocalCatalog(github(data, digest="0" * 64)))
    wrong = archive_of(tmp_path / "autre", "0.9.0")
    with pytest.raises(UpdateError, match="version annoncée"):
        installed.prepare("v0.2.0", LocalCatalog(github(wrong)))
    assert installed.version() == "0.1.0"


def test_request_file_only_accepts_a_version(tmp_path):
    path = tmp_path / "update-request.json"
    path.write_text('{"tag": "v1.2.3"}', encoding="utf-8")
    assert take_request(path) == "v1.2.3"
    assert not path.exists()
    for bad in ('{"tag": "v1.2.3; reboot"}', '["v1.2.3"]', "{"):
        path.write_text(bad, encoding="utf-8")
        with pytest.raises((UpdateError, ValueError)):
            take_request(path)
        assert not path.exists()


def service(tmp_path, installed, mode, data=b"x", **options):
    from app.core.database import Database

    folder = tmp_path / "donnees"
    AuthService(Database(folder / "panel.db")).set_password("mot-de-passe-de-test")
    catalog = LocalCatalog(github(data))
    updates = UpdateService(
        "0.1.0", folder, mode, catalog=catalog, updater=installed, **options
    )
    updates.check()
    return updates


def wait_for(condition):
    deadline = time.monotonic() + 10
    while not condition():
        assert time.monotonic() < deadline, "attente trop longue"
        time.sleep(0.02)


def test_service_mode_only_writes_a_request(tmp_path, installed):
    updates = service(tmp_path, installed, "service")
    assert updates.state()["latest"] == "v0.2.0"
    updates.start("v0.2.0")
    with pytest.raises(ConflictError):
        updates.start("v0.2.0")
    wait_for(installed.request_file.is_file)
    assert json.loads(installed.request_file.read_text("utf-8")) == {"tag": "v0.2.0"}
    backup = updates.backups()[0]
    assert backup["version"] == "v0.1.0" and backup["size"] > 0
    assert updates.job()["state"] == "running"


def test_supervisor_mode_prepares_then_asks_to_restart(tmp_path, installed):
    data = archive_of(tmp_path / "source", "0.2.0")
    updates = service(tmp_path, installed, "supervisor", data)
    asked = []
    updates.request_restart = lambda: asked.append(1)
    updates.start("v0.2.0")
    wait_for(lambda: asked)
    assert (installed.staged / "VERSION").read_text("utf-8").strip() == "0.2.0"


def test_update_is_refused_when_it_cannot_work(tmp_path, installed):
    with pytest.raises(ConflictError, match="install.sh"):
        service(tmp_path / "a", installed, None).start("v0.2.0")
    with pytest.raises(ConflictError, match="opération"):
        service(tmp_path / "b", installed, "service", busy=lambda: True).start("v0.2.0")
    with pytest.raises(ConflictError, match="déjà installée"):
        service(tmp_path / "c", installed, "service").start("v0.1.0")
    assert not installed.request_file.exists()
