"""Vérifie la syntaxe des modules JavaScript avec Node.js.

Utilisation : python scripts/dev/check_js.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("app/static/js", "demo", "site")


def main() -> int:
    node = shutil.which("node")
    if node is None:
        print("Node.js est introuvable.")
        return 2
    scripts = sorted(p for folder in FOLDERS for p in (ROOT / folder).rglob("*.js"))
    failures = 0
    for script in scripts:
        # Lecture par l'entrée standard : le type « module » est ainsi imposé.
        result = subprocess.run(
            [node, "--input-type=module", "--check"],
            input=script.read_bytes(),
            capture_output=True,
            check=False,
        )
        if result.returncode:
            failures += 1
            detail = result.stderr.decode("utf-8", errors="replace")
            print(f"{script.relative_to(ROOT)} :\n{detail}")
    print(f"{len(scripts)} fichiers vérifiés, {failures} en erreur")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
