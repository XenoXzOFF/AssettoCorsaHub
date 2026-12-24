"""Extrait du CHANGELOG les notes d'une version, après contrôle du numéro.

Utilisation : python scripts/dev/release_notes.py v0.1.0
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def release_notes(tag: str, changelog: str, version: str) -> str:
    """Refuse une étiquette différente du fichier VERSION ou sans notes."""
    if tag != f"v{version}":
        raise SystemExit(f"L'étiquette {tag} ne correspond pas à VERSION ({version}).")
    pattern = rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## |\Z)"
    match = re.search(pattern, changelog, flags=re.MULTILINE | re.DOTALL)
    if not match or not match[1].strip():
        raise SystemExit(f"CHANGELOG.md ne décrit pas la version {version}.")
    return match[1].strip()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(
        release_notes(
            sys.argv[1],
            (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"),
            (ROOT / "VERSION").read_text(encoding="utf-8").strip(),
        )
    )
