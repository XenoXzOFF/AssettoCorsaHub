"""Validation des chemins : seule porte d'entrée pour un nom de fichier externe."""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath

from app.core.errors import UnsafePathError

# Noms réservés par Windows, refusés partout pour garder des données portables.
_RESERVED = {"con", "prn", "aux", "nul"}
_RESERVED |= {f"{prefix}{i}" for prefix in ("com", "lpt") for i in range(1, 10)}
_FORBIDDEN = set('<>:"|?*')


def normalize_relative(name: str) -> PurePosixPath:
    """Convertit un nom externe en chemin relatif sûr, ou lève une erreur."""
    unified = name.replace("\\", "/")
    if unified.startswith("/"):
        raise UnsafePathError(f"Chemin absolu refusé : {name!r}")
    parts = [part for part in unified.split("/") if part not in ("", ".")]
    if not parts:
        raise UnsafePathError("Chemin vide refusé.")
    for part in parts:
        if part == "..":
            raise UnsafePathError(f"Chemin sortant du dossier cible refusé : {name!r}")
        if any(char in _FORBIDDEN or ord(char) < 32 for char in part):
            raise UnsafePathError(f"Caractère interdit dans le chemin : {name!r}")
        if part.endswith((" ", ".")) or part.split(".")[0].lower() in _RESERVED:
            raise UnsafePathError(f"Nom de fichier non portable refusé : {name!r}")
    return PurePosixPath(*parts)


def safe_join(root: Path, name: str) -> Path:
    """Joint un nom externe à une racine, liens symboliques compris."""
    base = root.resolve()
    candidate = (base / normalize_relative(name)).resolve()
    if not candidate.is_relative_to(base):
        raise UnsafePathError(f"Chemin sortant du dossier cible refusé : {name!r}")
    return candidate


def validate_install_dir(raw: str | Path) -> Path:
    """Vérifie qu'un dossier peut accueillir un serveur sans risque."""
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise UnsafePathError("Le dossier d'installation doit être un chemin absolu.")
    path = path.resolve()
    protected = {Path(path.anchor), Path.home().resolve()}
    system_trees: list[Path] = []
    if os.name == "nt":
        for variable in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)"):
            if value := os.environ.get(variable):
                system_trees.append(Path(value).resolve())
    else:
        names = ("bin", "boot", "dev", "etc", "lib", "proc", "sbin", "sys", "System")
        system_trees = [Path("/") / name for name in names]
        protected |= {Path("/usr"), Path("/var"), Path("/opt"), Path("/home"), Path("/Users")}
    if path in protected or any(path.is_relative_to(tree) for tree in system_trees):
        raise UnsafePathError(f"Dossier système refusé : {path}. Choisissez un sous-dossier dédié.")
    if path.exists() and not path.is_dir():
        raise UnsafePathError("Le chemin choisi désigne un fichier, pas un dossier.")
    return path
