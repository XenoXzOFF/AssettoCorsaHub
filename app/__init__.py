"""AssettoServer Manager : panneau d'administration pour AssettoServer."""

from pathlib import Path

_VERSION_FILE = Path(__file__).resolve().parent.parent / "VERSION"

# Version du panel, à ne pas confondre avec celle d'AssettoServer.
__version__ = (
    _VERSION_FILE.read_text(encoding="utf-8").strip() if _VERSION_FILE.is_file() else "inconnue"
)
