"""Tâches longues exécutées en arrière-plan, avec progression."""

from __future__ import annotations

import logging
import secrets
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from app.core.errors import ConflictError, PanelError
from app.services.installations import NotFoundError
from app.services.installer import Progress

logger = logging.getLogger("asm.jobs")
MAX_KEPT = 50


class JobManager:
    """Une seule opération à la fois par dossier d'installation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict] = {}
        self._busy: set[Path] = set()

    @contextmanager
    def reserve(self, path: Path) -> Iterator[None]:
        """Bloque les autres opérations sur ce dossier."""
        key = path.resolve()
        with self._lock:
            if key in self._busy:
                raise ConflictError("Une opération est déjà en cours sur cette installation.")
            self._busy.add(key)
        try:
            yield
        finally:
            with self._lock:
                self._busy.discard(key)

    def start(
        self,
        path: Path,
        action: str,
        work: Callable[[Callable[[Progress], None]], dict],
        label: str = "",
    ) -> str:
        """Lance la tâche et renvoie son identifiant."""
        reservation = self.reserve(path)
        reservation.__enter__()
        job_id = secrets.token_hex(8)
        job = {
            "id": job_id,
            "action": action,
            "label": label,
            "state": "running",
            "step": "start",
            "message": "Préparation",
            "percent": 0,
            "result": None,
        }

        def update(**values: object) -> None:
            with self._lock:
                job.update(values)

        def progress(item: Progress) -> None:
            update(step=item.step, message=item.message, percent=item.percent)

        def run() -> None:
            try:
                result = work(progress)
            except PanelError as exc:
                final = {"state": "error", "message": exc.message}
            except Exception:
                logger.exception("Échec inattendu de la tâche %s", action)
                final = {"state": "error", "message": "Erreur inattendue : voir les logs du panel."}
            else:
                final = {"state": "done", "percent": 100, "result": result}
            reservation.__exit__(None, None, None)
            update(**final)

        with self._lock:
            finished = [key for key, item in self._jobs.items() if item["state"] != "running"]
            for key in finished[: max(0, len(self._jobs) - MAX_KEPT)]:
                del self._jobs[key]
            self._jobs[job_id] = job
        threading.Thread(target=run, daemon=True, name=f"job-{action}").start()
        return job_id

    def active(self) -> list[dict]:
        """Tâches en cours, affichées en direct dans tous les onglets."""
        with self._lock:
            return [dict(job) for job in self._jobs.values() if job["state"] == "running"]

    def busy(self) -> bool:
        """Indique si une opération, longue ou brève, est en cours."""
        with self._lock:
            return bool(self._busy)

    def get(self, job_id: str) -> dict:
        with self._lock:
            if job_id not in self._jobs:
                raise NotFoundError("Tâche introuvable.")
            return dict(self._jobs[job_id])
