"""Contenu du serveur : circuits, voitures, skins et import de ZIP."""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from app.core.errors import ArchiveError, ConflictError, PanelError
from app.core.paths import normalize_relative, safe_join
from app.services.archives import extract_archive
from app.services.installations import NotFoundError
from app.services.installer import apply_files

KINDS = ("cars", "tracks")
_BLOCKED = {
    ".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".ps1", ".sh", ".vbs", ".js", ".msi",
    ".scr", ".com", ".lnk",
}  # fmt: skip


def _folders(path: Path) -> list[Path]:
    if not path.is_dir():
        return []
    return sorted((p for p in path.iterdir() if p.is_dir()), key=lambda p: p.name.lower())


def list_content(root: Path) -> dict:
    """Inventaire des voitures et des circuits présents."""
    cars = [
        {
            "name": car.name,
            "skins": [skin.name for skin in _folders(car / "skins")],
            "has_data": any(car.glob("data*.acd")),
        }
        for car in _folders(root / "content" / "cars")
    ]
    tracks = []
    for track in _folders(root / "content" / "tracks"):
        layouts = {f.name for f in _folders(track) if (f / "data" / "surfaces.ini").is_file()}
        layouts |= {f.name for f in _folders(track / "ui")}
        tracks.append(
            {
                "name": track.name,
                "layouts": sorted(layouts),
                "has_ai": any(track.rglob("fast_lane.ai*")),
            }
        )
    return {"cars": cars, "tracks": tracks}


def browse(root: Path, relative: str = "") -> list[dict]:
    """Contenu d'un dossier de l'installation, en lecture seule."""
    folder = safe_join(root, relative) if relative.strip("/\\ ") else root.resolve()
    if not folder.is_dir():
        raise NotFoundError("Dossier introuvable.")
    entries = []
    for item in folder.iterdir():
        if item.is_symlink() or item.name.startswith(".asm-"):
            continue
        is_dir = item.is_dir()
        entries.append(
            {
                "name": item.name,
                "path": item.relative_to(root.resolve()).as_posix(),
                "directory": is_dir,
                "size": None if is_dir else item.stat().st_size,
            }
        )
    return sorted(entries, key=lambda e: (not e["directory"], e["name"].lower()))


def _relative_to_kind(name: str, kind: str) -> str:
    """Accepte « voiture/... » comme « .../content/cars/voiture/... »."""
    parts = name.split("/")
    lowered = [part.lower() for part in parts]
    for index in range(len(parts) - 1):
        if lowered[index : index + 2] == ["content", kind]:
            parts = parts[index + 2 :]
            break
    if len(parts) < 2:
        raise ArchiveError(f"Chaque élément doit être dans son propre dossier : {name}")
    if Path(parts[-1]).suffix.lower() in _BLOCKED:
        raise ArchiveError(f"Fichier exécutable refusé : {name}")
    return "/".join(parts)


def import_archive(
    root: Path,
    archive: Path,
    kind: str,
    *,
    overwrite: bool,
    backup: Callable[[], object],
) -> dict:
    """Importe un ZIP dans content/cars ou content/tracks."""
    if kind not in KINDS:
        raise PanelError("Le type de contenu doit être cars ou tracks.")
    workdir = Path(tempfile.mkdtemp(prefix=".asm-", dir=root))
    try:
        raw = workdir / "raw"
        staging = workdir / "staging"
        names = extract_archive(archive, raw)
        targets = {name: _relative_to_kind(name, kind) for name in names}
        if len({target.lower() for target in targets.values()}) != len(targets):
            raise ArchiveError("Plusieurs fichiers de l'archive ont la même destination.")
        for name, target in targets.items():
            destination = safe_join(staging, target)
            destination.parent.mkdir(parents=True, exist_ok=True)
            (raw / name).replace(destination)
        folder = root / "content" / kind
        folder.mkdir(parents=True, exist_ok=True)
        files = sorted(targets.values())
        existing = [name for name in files if safe_join(folder, name).exists()]
        if existing and not overwrite:
            sample = ", ".join(existing[:5])
            raise ConflictError(f"{len(existing)} fichier(s) existent déjà : {sample}")
        if existing:
            backup()
        count = apply_files(staging, folder, files, [], workdir / "rollback")
    except OSError as exc:
        raise PanelError(f"Import impossible : {exc}") from exc
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    return {"files": count, "items": sorted({name.split("/")[0] for name in files})}


def delete_item(root: Path, kind: str, name: str, backup: Callable[[], object]) -> None:
    """Supprime une voiture ou un circuit après sauvegarde du contenu."""
    if kind not in KINDS or len(normalize_relative(name).parts) != 1:
        raise PanelError("Élément de contenu invalide.")
    path = safe_join(root / "content" / kind, name)
    if not path.is_dir():
        raise NotFoundError("Élément de contenu introuvable.")
    backup()
    try:
        shutil.rmtree(path)
    except OSError as exc:
        raise PanelError(f"Suppression incomplète : {exc}") from exc
