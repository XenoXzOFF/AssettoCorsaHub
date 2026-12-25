"""Remplacement du programme par une autre version publiée.

Deux façons de l'exécuter :
- « service » : une unité systemd root, déclenchée par un fichier de demande.
                Le panel, sans privilège, ne transmet qu'un numéro de version ;
- « supervisor » : le processus parent du panel, dans une installation où le
                compte du panel possède déjà le programme.

Ce module n'importe que la bibliothèque standard au chargement : sous Windows,
les bibliothèques déjà chargées ne pourraient pas être remplacées.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVICE = "assettoserver-manager"
RESTART_CODE = 75
# Jamais remplacés : données, réglages et environnement Python.
KEPT = {".env", ".git", ".update", ".venv", "data", "dist"}
REQUIRED = ("app/__main__.py", "app/updater.py", "requirements.txt", "VERSION")
_TAG = re.compile(r"v\d+\.\d+\.\d+")
logger = logging.getLogger("asm.updater")


class UpdateError(Exception):
    """Échec dont le message peut être affiché."""


class Updater:
    """Étapes d'une mise à jour dans un dossier d'installation."""

    def __init__(self, root: Path = ROOT) -> None:
        self.root = root
        self.work = root / ".update"
        self.status_file = self.work / "status.json"
        self.request_file = root / "data" / "update-request.json"
        self.staged = self.work / "staged"
        self.previous = self.work / "previous"
        self.tag = ""

    # --- État, lu par le panel ---------------------------------------------

    def status(self) -> dict | None:
        try:
            return json.loads(self.status_file.read_text("utf-8"))
        except (OSError, ValueError):
            return None

    def report(self, percent: int, message: str, state: str = "running") -> None:
        self.work.mkdir(exist_ok=True)
        data = {"state": state, "tag": self.tag, "percent": percent, "message": message}
        partial = self.status_file.with_suffix(".part")
        partial.write_text(json.dumps({**data, "at": time.time()}), encoding="utf-8")
        partial.chmod(0o644)
        for attempt in range(20):
            try:
                partial.replace(self.status_file)
                return
            except PermissionError:
                # Sous Windows, le panel peut être en train de lire ce fichier.
                if attempt == 19:
                    raise
                time.sleep(0.05)

    def version(self) -> str:
        return (self.root / "VERSION").read_text("utf-8").strip()

    # --- Préparation, pendant que le panel fonctionne ----------------------

    def prepare(self, tag: str, catalog=None) -> None:
        """Télécharge, contrôle et extrait la version sans rien remplacer."""
        from app.services.archives import extract_archive
        from app.services.panel_releases import PanelCatalog, choose

        self.tag = tag
        catalog = catalog or PanelCatalog()
        self.report(10, "Recherche de la version")
        self._refuse_local_changes()
        release = choose(catalog.list(), self.version(), tag)
        raw, archive = self.work / "raw", self.work / "panel.zip"
        shutil.rmtree(self.staged, ignore_errors=True)
        shutil.rmtree(raw, ignore_errors=True)
        self.staged.mkdir(parents=True)
        last = 0

        def progress(received: int, total: int) -> None:
            nonlocal last
            percent = 12 + int(received / max(1, total) * 43)
            if percent != last:
                last = percent
                self.report(percent, "Téléchargement")

        try:
            catalog.download(release, archive, progress)
            self.report(58, "Contrôle et extraction")
            extract_archive(archive, raw)
            self._stage(raw, tag)
        finally:
            archive.unlink(missing_ok=True)
            shutil.rmtree(raw, ignore_errors=True)
        self.report(65, "Version prête, remplacement du programme")

    def _stage(self, raw: Path, tag: str) -> None:
        folders = list(raw.iterdir())
        if len(folders) != 1 or not folders[0].is_dir():
            raise UpdateError("Contenu inattendu dans l'archive.")
        for name in REQUIRED:
            if not (folders[0] / name).is_file():
                raise UpdateError(f"Archive incomplète : {name} manque.")
        if f"v{(folders[0] / 'VERSION').read_text('utf-8').strip()}" != tag:
            raise UpdateError("L'archive ne contient pas la version annoncée.")
        for item in list(folders[0].iterdir()):
            if item.name not in KEPT:
                item.replace(self.staged / item.name)

    def _git(self, *arguments: str) -> subprocess.CompletedProcess | None:
        if not (self.root / ".git").exists() or not shutil.which("git"):
            return None
        command = ["git", "-c", f"safe.directory={self.root.as_posix()}", *arguments]
        return subprocess.run(command, cwd=self.root, capture_output=True, text=True, check=False)

    def _refuse_local_changes(self) -> None:
        result = self._git("status", "--porcelain", "--untracked-files=no")
        if result and result.returncode == 0 and result.stdout.strip():
            raise UpdateError("Des fichiers du programme ont été modifiés à la main.")

    # --- Remplacement ------------------------------------------------------

    def _swap(self) -> list[str]:
        """Met la nouvelle version en place et garde l'ancienne à côté."""
        shutil.rmtree(self.previous, ignore_errors=True)
        self.previous.mkdir()
        names = sorted(item.name for item in self.staged.iterdir())
        if "app" not in names:
            raise UpdateError("Aucune version prête à être installée.")
        done: list[str] = []
        try:
            for name in names:
                current = self.root / name
                done.append(name)
                if current.exists():
                    current.replace(self.previous / name)
                (self.staged / name).replace(current)
        except OSError as exc:
            self._undo(done)
            raise UpdateError(f"Remplacement impossible : {exc}.") from exc
        return done

    def _undo(self, names: list[str]) -> None:
        """Remet l'ancienne version, élément par élément."""
        for name in reversed(names):
            current, old = self.root / name, self.previous / name
            replaced = not (self.staged / name).exists()
            if replaced and current.is_dir():
                shutil.rmtree(current)
            elif replaced:
                current.unlink(missing_ok=True)
            if old.exists():
                old.replace(current)

    def _requirements(self) -> str:
        return (self.root / "requirements.txt").read_text("utf-8")

    def _install_requirements(self) -> None:
        command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q"]
        command += ["-r", str(self.root / "requirements.txt")]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode:
            logger.error("pip : %s", result.stderr[-2000:])
            raise UpdateError("L'installation des dépendances Python a échoué.")

    def apply(self, restart: Callable[[], None], healthy: Callable[[str], bool]) -> bool:
        """Remplace le programme, ou remet l'ancien si le nouveau ne répond pas."""
        self.tag = self.tag or (self.status() or {}).get("tag", "")
        before = self._requirements()
        self.report(70, "Remplacement du programme")
        try:
            names = self._swap()
        except (UpdateError, OSError) as exc:
            self.report(100, f"{exc} L'ancienne version reste en place.", "error")
            restart()
            return False
        changed = self._requirements() != before
        try:
            if changed:
                self.report(78, "Installation des dépendances")
                self._install_requirements()
            self.report(90, "Redémarrage du panel")
            restart()
            if not healthy(self.version()):
                raise UpdateError("La nouvelle version ne répond pas.")
        except (UpdateError, OSError, subprocess.SubprocessError) as exc:
            logger.error("Mise à jour annulée : %s", exc)
            self.report(95, "Échec, remise en place de l'ancienne version")
            self._undo(names)
            if changed:
                try:
                    self._install_requirements()
                except UpdateError as failure:
                    logger.error("Dépendances d'origine : %s", failure)
            restart()
            result = "L'ancienne version a été remise en place."
            if not healthy(self.version()):
                result = "L'ancienne version, remise en place, ne répond pas : voir les logs."
            self.report(100, f"{exc} {result}", "error")
            return False
        # Garde le suivi Git cohérent pour un dossier cloné.
        self._git("fetch", "--depth", "1", "origin", "tag", self.tag)
        self._git("reset", "--quiet", self.tag)
        shutil.rmtree(self.staged, ignore_errors=True)
        self.report(100, f"Panel {self.tag} installé", "done")
        return True


def wait_healthy(version: str, seconds: float = 60) -> bool:
    """Attend que le panel réponde avec la version attendue."""
    from app.core.config import load_settings

    settings = load_settings()
    host = "127.0.0.1" if settings.host in ("0.0.0.0", "::") else settings.host
    host = f"[{host}]" if ":" in host else host
    request = urllib.request.Request(
        f"http://{host}:{settings.port}/api/health", headers={"Host": settings.allowed_hosts[0]}
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with opener.open(request, timeout=3) as response:
                if json.load(response).get("version") == version:
                    return True
        except (OSError, ValueError):
            pass
        time.sleep(0.5)
    return False


def take_request(path: Path) -> str:
    """Lit puis retire la demande, écrite par un compte sans privilège."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        with os.fdopen(os.open(path, flags), "rb") as source:
            data = json.loads(source.read(1000))
    finally:
        path.unlink(missing_ok=True)
    tag = data.get("tag") if isinstance(data, dict) else None
    if not isinstance(tag, str) or not _TAG.fullmatch(tag):
        raise UpdateError("Demande de mise à jour invalide.")
    return tag


def service() -> int:
    """Traite une demande avec les droits root (unité systemd)."""
    from app.core.errors import PanelError

    os.umask(0o022)
    updater = Updater()

    def restart() -> None:
        subprocess.run(["systemctl", "restart", SERVICE], check=True)

    try:
        updater.prepare(take_request(updater.request_file))
    except (UpdateError, PanelError, OSError, ValueError) as exc:
        updater.report(100, str(exc), "error")
        return 1
    return 0 if updater.apply(restart, wait_healthy) else 1


def supervise() -> int:
    """Lance le panel et applique les mises à jour qu'il a préparées."""
    updater = Updater()
    environment = {**os.environ, "ASM_UPDATER": "supervisor"}
    child: subprocess.Popen | None = None
    stopping = False

    def start() -> None:
        nonlocal child
        if child and child.poll() is None:
            child.terminate()
            try:
                child.wait(15)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        child = subprocess.Popen([sys.executable, "-m", "app"], cwd=ROOT, env=environment)

    def stop(_signal: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True
        if child:
            child.terminate()

    signal.signal(signal.SIGTERM, stop)
    start()
    while True:
        try:
            code = child.wait()
        except KeyboardInterrupt:
            # Ctrl+C atteint aussi le panel, qui s'arrête de lui-même.
            stopping = True
            continue
        if stopping:
            return 0
        if code != RESTART_CODE:
            return code
        updater = Updater()
        updater.apply(start, wait_healthy)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(service())
