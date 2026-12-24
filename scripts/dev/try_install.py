"""Essai réel : installe la dernière version stable dans un dossier vide.

Utilisation : python scripts/dev/try_install.py data/essai-serveur
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.errors import PanelError  # noqa: E402
from app.services.installer import Installer, Progress  # noqa: E402
from app.services.releases import ReleaseCatalog  # noqa: E402
from app.services.system_info import detect_system  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    seen: set[str] = set()

    def show(progress: Progress) -> None:
        # Une seule ligne par étape, pour garder une sortie lisible.
        if progress.step not in seen:
            seen.add(progress.step)
            print(f"{progress.percent:3d} %  {progress.step} : {progress.message}")

    try:
        release = ReleaseCatalog().latest_stable()
        result = Installer(detect_system()).run(
            Path(argv[0]).resolve(), release, on_progress=show
        )
    except PanelError as exc:
        print(f"Échec ({exc.code}) : {exc.message}")
        return 1
    print(f"Version {result.version}, {result.changed_files} fichiers installés")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv[1:]))
