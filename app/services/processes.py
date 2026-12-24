"""Gestion multiplateforme du processus AssettoServer.

La sortie du serveur va dans un fichier et non dans un tube : le serveur
survit ainsi à un redémarrage du panel, qui le retrouve par son PID et sa date
de création.
"""

from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

import psutil

from app.core.database import Database, now
from app.core.errors import ConflictError, PanelError
from app.services.installer import find_executable

# AssettoServer change ses dossiers si ces variables, propres à systemd,
# existent. Celles du panel ne doivent donc pas lui être transmises.
_SYSTEMD_VARIABLES = {
    "STATE_DIRECTORY",
    "CACHE_DIRECTORY",
    "LOGS_DIRECTORY",
    "CONFIGURATION_DIRECTORY",
}


def default_command(path: Path) -> list[str]:
    executable = find_executable(path)
    if executable is None:
        raise PanelError("Exécutable AssettoServer introuvable : réparez l'installation.")
    return [str(executable)]


def _alive(process: psutil.Process) -> bool:
    try:
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False


class ProcessManager:
    """Démarre, surveille et arrête un processus par installation."""

    def __init__(
        self,
        database: Database,
        runtime_dir: Path,
        command: Callable[[Path], list[str]] = default_command,
    ) -> None:
        self._db = database
        self._runtime = runtime_dir
        self._command = command
        self._lock = threading.RLock()
        self._processes: dict[int, psutil.Process] = {}
        self._watchers: dict[int, threading.Thread] = {}
        self._scans: dict[int, float] = {}

    def output_path(self, installation_id: int) -> Path:
        """Fichier recevant la sortie du dernier démarrage."""
        return self._runtime / f"server-{installation_id}.log"

    def _record(self, installation_id: int) -> dict:
        sql = "SELECT * FROM processes WHERE installation_id = ?"
        return self._db.row(sql, installation_id) or {}

    def _remember(self, installation_id: int, process: psutil.Process) -> None:
        self._processes[installation_id] = process
        self._db.execute(
            "INSERT OR REPLACE INTO processes (installation_id, pid, create_time) "
            "VALUES (?, ?, ?)",
            installation_id,
            process.pid,
            process.create_time(),
        )

    def find(
        self, installation_id: int, path: Path, scan_after: float = 0
    ) -> psutil.Process | None:
        """Retrouve le processus actif, même lancé hors du panel.

        Parcourir tous les processus est long : scan_after espace ce parcours.
        """
        with self._lock:
            known = self._processes.get(installation_id)
            if known and _alive(known):
                return known
            self._processes.pop(installation_id, None)
            record = self._record(installation_id)
            if record.get("pid"):
                try:
                    process = psutil.Process(record["pid"])
                    same = abs(process.create_time() - record["create_time"]) < 1
                    if same and _alive(process):
                        self._processes[installation_id] = process
                        return process
                except psutil.Error:
                    pass
            executable = find_executable(path)
            if executable is None:
                return None
            if time.monotonic() - self._scans.get(installation_id, float("-inf")) < scan_after:
                return None
            self._scans[installation_id] = time.monotonic()
            expected = os.path.normcase(executable.resolve())
            for process in psutil.process_iter(["exe"]):
                exe = process.info["exe"]
                if exe and os.path.normcase(exe) == expected and _alive(process):
                    self._remember(installation_id, process)
                    return process
            return None

    def is_running(self, installation_id: int, path: Path) -> bool:
        return self.find(installation_id, path) is not None

    def start(self, installation_id: int, path: Path) -> int:
        """Lance le serveur et renvoie son PID."""
        with self._lock:
            if self.find(installation_id, path):
                raise ConflictError("Le serveur est déjà démarré.")
            command = self._command(path)
            env = {k: v for k, v in os.environ.items() if k not in _SYSTEMD_VARIABLES}
            options: dict = {}
            if os.name == "nt":
                # Un groupe distinct permet d'envoyer Ctrl+Pause au seul serveur.
                options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
            else:
                options["start_new_session"] = True
            self._runtime.mkdir(parents=True, exist_ok=True)
            try:
                with self.output_path(installation_id).open("wb") as output:
                    popen = subprocess.Popen(
                        command,
                        cwd=path,
                        env=env,
                        stdin=subprocess.DEVNULL,
                        stdout=output,
                        stderr=subprocess.STDOUT,
                        **options,
                    )
            except OSError as exc:
                self._db.log_operation(installation_id, "server_start", "error", str(exc))
                raise PanelError(f"Démarrage impossible : {exc}") from exc
            try:
                self._remember(installation_id, psutil.Process(popen.pid))
            except psutil.Error:
                # Le processus s'est arrêté aussitôt : le surveillant le notera.
                self._db.execute(
                    "INSERT OR REPLACE INTO processes (installation_id, pid, create_time) "
                    "VALUES (?, ?, 0)",
                    installation_id,
                    popen.pid,
                )
            self._db.log_operation(installation_id, "server_start", detail=f"PID {popen.pid}")
            watcher = threading.Thread(
                target=self._watch, args=(installation_id, popen), daemon=True
            )
            self._watchers[installation_id] = watcher
            watcher.start()
            return popen.pid

    def _watch(self, installation_id: int, popen: subprocess.Popen) -> None:
        code = popen.wait()
        self._mark_stopped(installation_id, popen.pid, code)

    def _mark_stopped(self, installation_id: int, pid: int, code: int | None) -> None:
        """Note la fin du processus et signale un arrêt non demandé."""
        with self._lock:
            record = self._record(installation_id)
            if record.get("pid") != pid:
                return
            unexpected = not record["stop_requested"]
            self._db.execute(
                "UPDATE processes SET pid = NULL, exit_code = ?, unexpected = ?, "
                "stopped_at = ? WHERE installation_id = ?",
                code,
                int(unexpected),
                now(),
                installation_id,
            )
            self._processes.pop(installation_id, None)
            detail = "code de sortie inconnu" if code is None else f"code de sortie {code}"
            action = "server_crash" if unexpected else "server_stop"
            self._db.log_operation(
                installation_id, action, "error" if unexpected else "ok", detail
            )

    def stop(self, installation_id: int, path: Path, timeout: float = 20) -> bool:
        """Arrête le serveur ; renvoie False s'il a fallu forcer l'arrêt."""
        with self._lock:
            process = self.find(installation_id, path)
            if process is None:
                raise ConflictError("Le serveur est déjà arrêté.")
            self._db.execute(
                "UPDATE processes SET stop_requested = 1 WHERE installation_id = ?",
                installation_id,
            )
            watcher = self._watchers.get(installation_id)
        try:
            family = [process, *process.children(recursive=True)]
        except psutil.Error:
            family = [process]
        graceful = self._ask_to_stop(process) and self._wait(process, timeout)
        for member in family:
            if _alive(member):
                try:
                    member.kill()
                except psutil.NoSuchProcess:
                    pass
                except psutil.AccessDenied as exc:
                    raise PanelError("Droits insuffisants pour arrêter ce processus.") from exc
        self._wait(process, 5)
        if watcher and watcher.is_alive():
            watcher.join(5)
        # Sans effet si le surveillant a déjà enregistré l'arrêt.
        self._mark_stopped(installation_id, process.pid, None)
        return graceful

    @staticmethod
    def _ask_to_stop(process: psutil.Process) -> bool:
        """Demande un arrêt propre, que .NET traite comme un Ctrl+C."""
        try:
            if os.name == "nt":
                # Échoue si le serveur n'est pas dans la console du panel.
                os.kill(process.pid, signal.CTRL_BREAK_EVENT)
            else:
                process.terminate()
        except (OSError, psutil.Error):
            return False
        return True

    @staticmethod
    def _wait(process: psutil.Process, timeout: float) -> bool:
        # Pas de psutil.wait() : il volerait le code de sortie au surveillant.
        deadline = time.monotonic() + timeout
        while _alive(process):
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.1)
        return True

    def status(self, installation_id: int, path: Path) -> dict:
        """État courant et consommation du serveur."""
        process = self.find(installation_id, path, scan_after=10)
        if process:
            try:
                memory = process.memory_info().rss
                for child in process.children(recursive=True):
                    memory += child.memory_info().rss
                return {
                    "state": "running",
                    "pid": process.pid,
                    "uptime": max(0, int(time.time() - process.create_time())),
                    "cpu_percent": round(process.cpu_percent() / (psutil.cpu_count() or 1), 1),
                    "memory_bytes": memory,
                    "exit_code": None,
                    "stopped_at": None,
                }
            except psutil.Error:
                pass
        record = self._record(installation_id)
        watcher = self._watchers.get(installation_id)
        if record.get("pid") and not (watcher and watcher.is_alive()):
            # Arrêt survenu pendant que le panel était éteint.
            self._mark_stopped(installation_id, record["pid"], None)
            record = self._record(installation_id)
        return {
            "state": "error" if record.get("unexpected") else "stopped",
            "pid": None,
            "uptime": 0,
            "cpu_percent": 0.0,
            "memory_bytes": 0,
            "exit_code": record.get("exit_code"),
            "stopped_at": record.get("stopped_at"),
        }
