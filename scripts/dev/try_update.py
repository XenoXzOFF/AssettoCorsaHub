"""Essai réel de la mise à jour du panel, sans version publiée sur GitHub.

service : en root, sur une machine jetable où install.sh a créé le service.
supervisor : partout, dans une copie temporaire du projet.

Une fausse version est construite depuis le code présent, installée pour de
vrai, puis une version cassée doit être refusée et l'ancienne remise en place.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SERVICE_ROOT = Path("/opt/assettoserver-manager")
IGNORED = {".git", ".venv", ".update", ".env", "data", "dist", "__pycache__"}


def copy_program(target: Path) -> None:
    for item in ROOT.iterdir():
        if item.name in IGNORED or item.name.startswith("."):
            continue
        if item.is_dir():
            ignore = shutil.ignore_patterns("__pycache__")
            shutil.copytree(item, target / item.name, ignore=ignore)
        else:
            shutil.copyfile(item, target / item.name)


def local_catalog(folder: Path, version: str, broken: bool):
    """Catalogue d'une seule version, lue sur le disque."""
    from app.services.panel_releases import PanelRelease
    from app.services.releases import Asset

    source = folder / f"assettoserver-manager-{version}"
    source.mkdir(parents=True)
    copy_program(source)
    (source / "VERSION").write_text(f"{version}\n", encoding="utf-8")
    if broken:
        (source / "app" / "main.py").write_text("raise RuntimeError\n", encoding="utf-8")
    archive = folder / f"{version}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
        for path in source.rglob("*"):
            if path.is_file():
                output.write(path, path.relative_to(folder).as_posix())
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    asset = Asset(archive.name, "", archive.stat().st_size, digest)

    class LocalCatalog:
        def list(self):
            return [PanelRelease(f"v{version}", "", "", "", asset, None)]

        def download(self, _release, target, progress):
            shutil.copyfile(archive, target)
            progress(asset.size, asset.size)

    return LocalCatalog()


def health(port: int) -> str:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=3) as response:
        return json.load(response)["version"]


def try_service(work: Path) -> None:
    from app.updater import SERVICE, Updater, wait_healthy

    updater = Updater(SERVICE_ROOT)
    before = updater.version()

    def restart() -> None:
        subprocess.run(["systemctl", "restart", SERVICE], check=True)

    updater.prepare("v9.9.8", local_catalog(work / "a", "9.9.8", broken=False))
    assert updater.apply(restart, wait_healthy), updater.status()
    assert health(8420) == "9.9.8"
    print(f"{before} -> 9.9.8 : le panel répond")
    updater = Updater(SERVICE_ROOT)
    updater.prepare("v9.9.9", local_catalog(work / "b", "9.9.9", broken=True))
    assert not updater.apply(restart, lambda version: wait_healthy(version, 10))
    assert health(8420) == "9.9.8"
    print("Version cassée : ancienne version remise en place")

    # Demande déposée comme le ferait le panel, traitée par l'unité systemd.
    updater.status_file.unlink()
    updater.request_file.write_text('{"tag": "v0.0.0"}', encoding="utf-8")
    deadline = time.monotonic() + 60
    while (updater.status() or {}).get("state") != "error":
        assert time.monotonic() < deadline, "l'unité de mise à jour n'a pas réagi"
        time.sleep(0.5)
    assert not updater.request_file.exists()
    print("Unité systemd : demande lue puis refusée,", updater.status()["message"])


def run_supervisor(root: Path, port: int, expected: str) -> dict:
    """Lance supervise(), dont le premier panel demande aussitôt la mise à jour."""
    code = (
        "import subprocess, sys, app.updater as updater\n"
        "real, calls = subprocess.Popen, []\n"
        "def popen(command, **options):\n"
        "    first = command[1:] == ['-m', 'app'] and not calls\n"
        "    calls.extend([1] * first)\n"
        "    command = [sys.executable, '-c', 'raise SystemExit(75)'] if first else command\n"
        "    return real(command, **options)\n"
        "subprocess.Popen = popen\n"
        "wait = updater.wait_healthy\n"
        "updater.wait_healthy = lambda version: wait(version, 20)\n"
        "updater.supervise()\n"
    )
    environment = {
        **os.environ,
        "ASM_PORT": str(port),
        "ASM_HOST": "127.0.0.1",
        "ASM_DATA_DIR": str(root / "data"),
        "PYTHONPATH": str(root),
        "PYTHONIOENCODING": "utf-8",
    }
    process = subprocess.Popen([sys.executable, "-c", code], cwd=root, env=environment)
    status = root / ".update" / "status.json"
    try:
        deadline = time.monotonic() + 90
        while True:
            assert time.monotonic() < deadline, "le superviseur n'a pas terminé"
            time.sleep(0.5)
            try:
                state = json.loads(status.read_text("utf-8"))
                if state["state"] != "running" and health(port) == expected:
                    return state
            except (OSError, ValueError):
                continue
    finally:
        import psutil

        for child in psutil.Process(process.pid).children(recursive=True):
            child.kill()
        process.kill()
        process.wait()


def try_supervisor(work: Path) -> None:
    from app.updater import Updater

    root = work / "panel"
    root.mkdir()
    copy_program(root)
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
    Updater(root).prepare("v9.9.8", local_catalog(work / "a", "9.9.8", broken=False))
    state = run_supervisor(root, port, "9.9.8")
    assert state["state"] == "done", state
    print("Mise à jour appliquée, le panel 9.9.8 répond")
    Updater(root).prepare("v9.9.9", local_catalog(work / "b", "9.9.9", broken=True))
    state = run_supervisor(root, port, "9.9.8")
    assert state["state"] == "error", state
    print("Version cassée :", state["message"])


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "supervisor"
    # En mode service, les réglages et le code sont ceux de l'installation.
    sys.path.insert(0, str(SERVICE_ROOT if mode == "service" else ROOT))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        (try_service if mode == "service" else try_supervisor)(Path(folder))
    assert threading.active_count() == 1
    print("Essai réussi")
    return 0


if __name__ == "__main__":
    sys.exit(main())
