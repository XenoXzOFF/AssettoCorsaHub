"""Liens « Install missing content », hébergement, joueurs et listes d'accès."""

import io
import json
import socket
import zipfile

import httpx
import pytest

from app.core.database import Database
from app.core.errors import ConflictError, PanelError
from app.services import players
from app.services.downloads import Downloads, check_link, used_content


@pytest.fixture
def server(tmp_path):
    root = tmp_path / "serveur"
    (root / "cfg").mkdir(parents=True)
    (root / "cfg" / "server_cfg.ini").write_text(
        "[SERVER]\nTRACK=csp/2144/../mon_circuit\n", encoding="utf-8"
    )
    models = ("ma_voiture", "sans_modele", "ks_mazda_mx5_cup", "ma_voiture")
    text = "".join(f"[CAR_{i}]\nMODEL={model}\nSKIN=a\n\n" for i, model in enumerate(models))
    (root / "cfg" / "entry_list.ini").write_text(text, encoding="utf-8")
    for name in (
        "cars/ma_voiture/voiture.kn5",
        "cars/ma_voiture/data.acd",
        "cars/sans_modele/data.acd",
        "cars/ks_mazda_mx5_cup/voiture.kn5",
        "tracks/mon_circuit/circuit.kn5",
    ):
        path = root / "content" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
    return root


@pytest.fixture
def downloads(tmp_path):
    service = Downloads(Database(tmp_path / "panel.db"), tmp_path / "zip")
    yield service
    service.host.stop()


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as listener:
        return listener.getsockname()[1]


def publish(downloads, root, wanted=None):
    saved = []
    result = downloads.publish(1, root, wanted or {}, lambda: saved.append(1), lambda _p: None)
    assert saved == [1]
    return result, json.loads((root / "cfg/cm_content/content.json").read_text("utf-8"))


def test_used_content_follows_the_configuration(server):
    cars, track = used_content(server)
    assert cars == ["ks_mazda_mx5_cup", "ma_voiture", "sans_modele"]
    assert track == "mon_circuit"


def test_links_are_written_and_unknown_keys_kept(server, downloads):
    folder = server / "cfg" / "cm_content"
    folder.mkdir()
    old = {
        "cars": {"ma_voiture": {"url": "https://a.example/1.zip", "skins": {"x": {"url": "u"}}}},
        "autre": 1,
    }
    (folder / "content.json").write_text(json.dumps(old), encoding="utf-8")
    assert downloads.describe(1, server)["cars"][1]["url"] == "https://a.example/1.zip"
    wanted = {"cars/ma_voiture": {"url": "https://cdn.example/v.zip", "version": "1.2"}}
    result, data = publish(downloads, server, wanted)
    assert data["cars"]["ma_voiture"] == {
        "skins": {"x": {"url": "u"}},
        "url": "https://cdn.example/v.zip",
        "version": "1.2",
    }
    assert data["autre"] == 1 and result["links"] == 1
    # Sans hébergement ni lien, rien n'est annoncé pour les autres.
    assert set(data["cars"]) == {"ma_voiture"} and "track" not in data


def test_without_link_the_panel_serves_the_files(server, downloads):
    port = free_port()
    downloads.configure(True, port, "127.0.0.1")
    result, data = publish(downloads, server)
    assert result == {"links": 0, "hosted": 2, "skipped": ["ks_mazda_mx5_cup", "sans_modele"]}
    response = httpx.get(data["cars"]["ma_voiture"]["url"], trust_env=False)
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert sorted(archive.namelist()) == [
            "content/cars/ma_voiture/data.acd",
            "content/cars/ma_voiture/voiture.kn5",
        ]
    partial = httpx.get(data["track"]["url"], headers={"Range": "bytes=0-3"}, trust_env=False)
    assert partial.status_code == 206 and partial.content == b"PK\x03\x04"
    base = f"http://127.0.0.1:{port}"
    for path in ("/", "/contenu/1/cars/..%2F..%2Fpanel.db", "/contenu/1/autre/a.zip", "/api/session"):
        assert httpx.get(base + path, trust_env=False).status_code == 404
    state = downloads.describe(1, server)
    assert [car["problem"] for car in state["cars"]] == ["original", None, "incomplete"]
    # L'adresse créée par le panel n'est pas présentée comme un lien saisi.
    assert state["track"]["url"] == "" and state["track"]["published"]


def test_archive_is_rebuilt_only_after_a_change(server, downloads):
    downloads.configure(True, free_port(), "127.0.0.1")
    publish(downloads, server)
    archive = downloads.folder / "1" / "cars" / "ma_voiture.zip"
    first = archive.stat().st_mtime_ns
    publish(downloads, server)
    assert archive.stat().st_mtime_ns == first
    (server / "content/cars/ma_voiture/son.bank").write_bytes(b"nouveau")
    publish(downloads, server)
    with zipfile.ZipFile(archive) as opened:
        assert len(opened.namelist()) == 3


def test_hosting_settings_are_checked(downloads):
    with pytest.raises(PanelError, match="adresse publique"):
        downloads.configure(True, 9000, "")
    for bad in ("a b", "http://", "x/../y"):
        with pytest.raises(PanelError):
            downloads.configure(True, 9000, bad)
    with socket.create_server(("", 0)) as listener, pytest.raises(ConflictError):
        downloads.configure(True, listener.getsockname()[1], "jeu.example")
    for bad in ("ftp://a.example/x", "javascript:alert(1)", "https://", "https://a.example/a b"):
        with pytest.raises(PanelError):
            check_link(bad)


def test_player_command_checks_the_slot():
    present = [{"slot": 3, "name": "Alice", "car": "x"}]
    assert players.command("kick", present, 3, "Alice", " trop \n lent ") == "kick 3 trop lent"
    with pytest.raises(ConflictError):
        players.command("ban", present, 3, "Bob", "")


def test_access_lists(tmp_path):
    steam = "76561198000000001"
    players.write_list(tmp_path, "admins", [steam, f" {steam} ", ""])
    assert (tmp_path / "admins.txt").read_text("utf-8") == f"{steam}\n"
    assert players.read_list(tmp_path, "admins") == [steam]
    with pytest.raises(PanelError):
        players.write_list(tmp_path, "admins", ["123"])
    with pytest.raises(PanelError):
        players.read_list(tmp_path, "../panel")
