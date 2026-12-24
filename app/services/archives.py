"""Extraction sûre des archives ZIP et TAR.GZ.

Tous les membres sont contrôlés avant la première écriture : chemins, liens,
doublons, nombre de fichiers et taille. La taille est aussi vérifiée pendant
l'écriture, car celle annoncée par une archive peut être fausse.
"""

from __future__ import annotations

import stat
import tarfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from app.core.errors import ArchiveError, ConflictError
from app.core.paths import normalize_relative, safe_join

CHUNK = 256 * 1024


@dataclass(frozen=True)
class ArchiveLimits:
    max_files: int = 20_000
    max_bytes: int = 4 * 1024**3


@dataclass(frozen=True)
class _Member:
    path: str
    size: int
    executable: bool
    open: Callable[[], IO[bytes]]


def _zip_members(archive: zipfile.ZipFile) -> list[_Member]:
    members = []
    for info in archive.infolist():
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode):
            raise ArchiveError(f"Lien symbolique refusé : {info.filename}")
        if info.flag_bits & 0x1:
            raise ArchiveError("Les archives protégées par mot de passe sont refusées.")
        if info.is_dir():
            continue
        path = str(normalize_relative(info.filename))
        members.append(
            _Member(path, info.file_size, bool(mode & 0o111), lambda i=info: archive.open(i))
        )
    return members


def _tar_members(archive: tarfile.TarFile) -> list[_Member]:
    members = []
    for info in archive.getmembers():
        if info.isdir():
            continue
        if not info.isreg():
            raise ArchiveError(f"Lien ou fichier spécial refusé : {info.name}")
        path = str(normalize_relative(info.name))
        members.append(
            _Member(path, info.size, bool(info.mode & 0o111), lambda i=info: archive.extractfile(i))
        )
    return members


def _check(members: list[_Member], limits: ArchiveLimits) -> None:
    if not members:
        raise ArchiveError("L'archive ne contient aucun fichier.")
    if len(members) > limits.max_files:
        raise ArchiveError(f"L'archive contient trop de fichiers ({len(members)}).")
    if sum(member.size for member in members) > limits.max_bytes:
        raise ArchiveError("Le contenu de l'archive dépasse la taille autorisée.")
    # Comparaison sans casse : Windows et macOS confondraient ces fichiers.
    if len({member.path.lower() for member in members}) != len(members):
        raise ArchiveError("L'archive contient plusieurs fois le même fichier.")


def _write(
    members: list[_Member],
    destination: Path,
    limits: ArchiveLimits,
    overwrite: bool,
    on_progress: Callable[[int, int], None] | None,
) -> list[str]:
    targets = [safe_join(destination, member.path) for member in members]
    if not overwrite:
        existing = [m.path for m, t in zip(members, targets, strict=True) if t.exists()]
        if existing:
            sample = ", ".join(existing[:5])
            raise ConflictError(f"{len(existing)} fichier(s) existent déjà : {sample}")
    written = 0
    for index, (member, target) in enumerate(zip(members, targets, strict=True), start=1):
        target.parent.mkdir(parents=True, exist_ok=True)
        with member.open() as source, target.open("wb") as output:
            while chunk := source.read(CHUNK):
                written += len(chunk)
                if written > limits.max_bytes:
                    raise ArchiveError("Le contenu réel dépasse la taille autorisée.")
                output.write(chunk)
        if member.executable:
            target.chmod(0o755)
        if on_progress:
            on_progress(index, len(members))
    return [member.path for member in members]


def extract_archive(
    archive: Path,
    destination: Path,
    *,
    limits: ArchiveLimits | None = None,
    overwrite: bool = False,
    on_progress: Callable[[int, int], None] | None = None,
) -> list[str]:
    """Extrait une archive et renvoie la liste des fichiers écrits."""
    limits = limits or ArchiveLimits()
    destination.mkdir(parents=True, exist_ok=True)
    try:
        if zipfile.is_zipfile(archive):
            with zipfile.ZipFile(archive) as handle:
                members = _zip_members(handle)
                _check(members, limits)
                return _write(members, destination, limits, overwrite, on_progress)
        with tarfile.open(archive, "r:*") as handle:
            members = _tar_members(handle)
            _check(members, limits)
            return _write(members, destination, limits, overwrite, on_progress)
    except (zipfile.BadZipFile, tarfile.TarError, EOFError) as exc:
        raise ArchiveError("Archive illisible ou endommagée.") from exc
