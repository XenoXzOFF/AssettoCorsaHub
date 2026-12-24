"""Détection, catalogue, téléchargement et installation, sans accès réseau."""

import hashlib
import zipfile
from pathlib import Path

import httpx
import pytest

from app.core.errors import (
    ConflictError,
    DownloadError,
    InstallError,
    UnsupportedPlatformError,
)
from app.services import installer as installer_module
from app.services.downloader import download_asset
from app.services.installer import Installer, InstallMode, read_marker
from app.services.releases import (
    DOWNLOAD_PREFIX,
    Asset,
    Release,
    asset_name_for,
    parse_release,
)
from app.services.system_info import SystemInfo, detect_system, normalize_arch

WINDOWS = SystemInfo("windows", "x64", "Windows de test", "3.12.0", "windows", False)
NAME = "assetto-server-win-x64.zip"


@pytest.fixture(autouse=True)
def plenty_of_space(monkeypatch):
    """Les tests ne dépendent pas de la place libre sur la machine."""
    monkeypatch.setattr(installer_module, "free_space", lambda _path: 10 * 1024**3)


def test_install_refuses_full_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(installer_module, "free_space", lambda _path: 1024)
    with pytest.raises(InstallError, match="Espace disque"):
        make_installer({"AssettoServer.exe": "v1"}).run(tmp_path / "s", make_release("v1"))
    assert not (tmp_path / "s").exists()


def test_initial_admin_password_is_random(tmp_path):
    configs = []
    for name in ("a", "b"):
        installer_module.write_initial_config(tmp_path / name)
        configs.append((tmp_path / name / "cfg/server_cfg.ini").read_text())
    assert "ADMIN_PASSWORD=\n" not in configs[0]
    assert configs[0] != configs[1]


def make_release(tag: str, sha256: str | None = None, size: int = 10) -> Release:
    asset = Asset(NAME, f"{DOWNLOAD_PREFIX}{tag}/{NAME}", size, sha256)
    return Release(tag, False, "", "", (asset,))


def make_installer(files: dict[str, str]) -> Installer:
    def fake_download(_asset, destination, _progress):
        with zipfile.ZipFile(destination, "w") as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        return False

    return Installer(WINDOWS, download=fake_download, verify=lambda _path: None)


def test_detection_and_architectures():
    info = detect_system()
    assert info.os and info.arch and info.python
    assert normalize_arch("AMD64") == normalize_arch("x86_64") == "x64"
    assert normalize_arch("aarch64") == "arm64"


def test_macos_has_no_official_build():
    with pytest.raises(UnsupportedPlatformError, match="macOS"):
        asset_name_for("macos", "arm64")


def test_unofficial_urls_are_dropped():
    release = parse_release(
        {
            "tag_name": "v1",
            "assets": [{"name": NAME, "size": 1, "browser_download_url": "https://exemple.org/x"}],
        }
    )
    assert release.assets == ()


def client_for(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_download_checks_digest(tmp_path):
    content = b"archive"
    good = hashlib.sha256(content).hexdigest()
    client = client_for(lambda _request: httpx.Response(200, content=content))
    asset = make_release("v1", good, len(content)).assets[0]
    assert download_asset(asset, tmp_path / "ok.zip", client=client) is True
    bad = make_release("v1", "0" * 64, len(content)).assets[0]
    with pytest.raises(DownloadError, match="SHA-256"):
        download_asset(bad, tmp_path / "bad.zip", client=client)
    assert [p.name for p in tmp_path.iterdir()] == ["ok.zip"]


def test_download_refuses_untrusted_redirect(tmp_path):
    client = client_for(
        lambda _request: httpx.Response(302, headers={"location": "https://exemple.org/x"})
    )
    with pytest.raises(DownloadError, match="non autorisé"):
        download_asset(make_release("v1").assets[0], tmp_path / "x.zip", client=client)


def test_fresh_install(tmp_path):
    target = tmp_path / "serveur"
    steps = []
    make_installer({"AssettoServer.exe": "v1"}).run(
        target, make_release("v1"), on_progress=lambda p: steps.append(p.percent)
    )
    assert "INFINITE=1" in (target / "cfg/server_cfg.ini").read_text()
    assert read_marker(target)["version"] == "v1"
    assert steps == sorted(steps) and steps[-1] == 100
    assert not list(target.glob(".asm-*"))


def test_install_refuses_non_empty_folder(tmp_path):
    (tmp_path / "photo.jpg").write_text("x")
    with pytest.raises(ConflictError):
        make_installer({"AssettoServer.exe": "v1"}).run(tmp_path, make_release("v1"))


def test_failed_install_leaves_no_folder(tmp_path):
    target = tmp_path / "serveur"
    with pytest.raises(InstallError):
        make_installer({"autre.txt": "x"}).run(target, make_release("v1"))
    assert not target.exists()


@pytest.fixture
def installed(tmp_path) -> Path:
    target = tmp_path / "serveur"
    make_installer({"AssettoServer.exe": "v1", "ancien.dll": "x"}).run(target, make_release("v1"))
    (target / "cfg/server_cfg.ini").write_text("MA CONFIG")
    return target


def test_update_keeps_user_data_and_removes_obsolete_files(installed):
    backups = []
    make_installer({"AssettoServer.exe": "v2", "cfg/server_cfg.ini": "défaut"}).run(
        installed, make_release("v2"), InstallMode.UPDATE, backup=backups.append
    )
    assert (installed / "AssettoServer.exe").read_text() == "v2"
    assert (installed / "cfg/server_cfg.ini").read_text() == "MA CONFIG"
    assert not (installed / "ancien.dll").exists()
    assert len(backups) == 1


def test_update_requires_backup_and_stopped_server(installed):
    update = make_installer({"AssettoServer.exe": "v2"})
    with pytest.raises(InstallError, match="sauvegarde"):
        update.run(installed, make_release("v2"), InstallMode.UPDATE)
    with pytest.raises(ConflictError, match="Arrêtez"):
        update.run(
            installed,
            make_release("v2"),
            InstallMode.UPDATE,
            backup=lambda _path: None,
            is_running=lambda _path: True,
        )


def test_failed_copy_is_rolled_back(installed, monkeypatch):
    def broken_copy(*_args, **_kwargs):
        raise OSError("disque plein")

    monkeypatch.setattr(installer_module.shutil, "copy2", broken_copy)
    with pytest.raises(InstallError, match="restauré"):
        make_installer({"AssettoServer.exe": "v2"}).run(
            installed, make_release("v2"), InstallMode.UPDATE, backup=lambda _path: None
        )
    assert (installed / "AssettoServer.exe").read_text() == "v1"
    assert (installed / "ancien.dll").exists()
    assert read_marker(installed)["version"] == "v1"


def test_repair_only_rewrites_damaged_files(installed):
    (installed / "ancien.dll").write_text("abîmé")
    result = make_installer({"AssettoServer.exe": "v1", "ancien.dll": "x"}).run(
        installed, make_release("v1"), InstallMode.REPAIR, backup=lambda _path: None
    )
    assert result.changed_files == 1
    assert (installed / "ancien.dll").read_text() == "x"
