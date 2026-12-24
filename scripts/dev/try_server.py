"""Essai réel : démarre une installation, affiche son état, puis l'arrête.

Utilisation : python scripts/dev/try_server.py data/essai-serveur
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.database import Database  # noqa: E402
from app.services.installations import InstallationRegistry  # noqa: E402
from app.services.processes import ProcessManager  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        database = Database(Path(folder) / "panel.db")
        entry = InstallationRegistry(database).add("Essai", Path(argv[0]).resolve())
        path = Path(entry["path"])
        manager = ProcessManager(database, Path(folder))
        manager.start(entry["id"], path)
        try:
            time.sleep(12)
            print("Pendant :", manager.status(entry["id"], path))
        finally:
            if manager.is_running(entry["id"], path):
                print("Arrêt propre :", manager.stop(entry["id"], path))
        print("Après :", manager.status(entry["id"], path))
        output = manager.output_path(entry["id"]).read_text(encoding="utf-8", errors="replace")
        print("Sortie du serveur :\n" + output[-5000:])
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv[1:]))
