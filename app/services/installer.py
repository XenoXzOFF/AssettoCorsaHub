"""Installation, mise à jour, réparation et réinstallation d'AssettoServer.

L'archive est extraite puis testée dans un dossier temporaire. Le serveur en
place n'est modifié qu'ensuite, et il est restauré si une copie échoue.
"""

from __future__ import annotations

import filecmp
import json
import secrets
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path

from app.core.errors import ConflictError, InstallError
from app.core.paths import safe_join, validate_install_dir
from app.services.archives import extract_archive
from app.services.downloader import download_asset
from app.services.releases import Release, select_asset
from app.services.system_info import SystemInfo, free_space

MARKER = ".assettoserver-manager.json"
EXECUTABLES = {"windows": "AssettoServer.exe", "linux": "AssettoServer"}
# Données de l'utilisateur : jamais remplacées par le contenu d'une archive.
USER_DIRS = ("cfg", "content", "presets", "logs", "crash", "cache")
MIN_FREE_BYTES = 500 * 1024**2

SERVER_CFG = """[SERVER]
NAME=AssettoServer
CONFIG_TRACK=
TRACK=imola
SUN_ANGLE=6
PASSWORD=
ADMIN_PASSWORD=
UDP_PORT=9600
TCP_PORT=9600
HTTP_PORT=8081
MAX_CLIENTS=2
CLIENT_SEND_INTERVAL_HZ=20
LOOP_MODE=1
FUEL_RATE=0
DAMAGE_MULTIPLIER=0
TYRE_WEAR_RATE=0
ALLOWED_TYRES_OUT=-1
ABS_ALLOWED=1
TC_ALLOWED=1
STABILITY_ALLOWED=0
AUTOCLUTCH_ALLOWED=0
TYRE_BLANKETS_ALLOWED=0
FORCE_VIRTUAL_MIRROR=0
REGISTER_TO_LOBBY=0
TIME_OF_DAY_MULT=1

[PRACTICE]
INFINITE=1

[DYNAMIC_TRACK]
SESSION_START=95

[WEATHER_0]
GRAPHICS=3_clear_type=15
BASE_TEMPERATURE_AMBIENT=18
BASE_TEMPERATURE_ROAD=6
VARIATION_AMBIENT=2
VARIATION_ROAD=1
WIND_BASE_SPEED_MIN=0
WIND_BASE_SPEED_MAX=0
WIND_BASE_DIRECTION=22
WIND_VARIATION_DIRECTION=0
"""

ENTRY_LIST = """[CAR_0]
MODEL=abarth500
SKIN=0_white_scorpion

[CAR_1]
MODEL=abarth500
SKIN=0_white_scorpion
"""


class InstallMode(StrEnum):
    INSTALL = "install"
    UPDATE = "update"
    REPAIR = "repair"
    REINSTALL = "reinstall"


@dataclass(frozen=True)
class Progress:
    """Avancement transmis à l'interface."""

    step: str
    message: str
    percent: int


@dataclass(frozen=True)
class InstallResult:
    path: str
    version: str
    checksum_verified: bool
    changed_files: int


ProgressCallback = Callable[[Progress], None]
BackupHook = Callable[[Path], object]


def find_executable(path: Path) -> Path | None:
    """Repère l'exécutable AssettoServer d'un dossier."""
    for name in EXECUTABLES.values():
        candidate = path / name
        if candidate.is_file():
            return candidate
    return None


def read_marker(path: Path) -> dict:
    """Lit les informations d'installation écrites par le panel."""
    try:
        data = json.loads((path / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_initial_config(path: Path) -> list[str]:
    """Crée les fichiers de configuration absents, sans toucher aux autres.

    extra_cfg.yml n'est pas créé ici : AssettoServer le génère au premier
    démarrage avec les options exactes de la version installée.
    """
    cfg = path / "cfg"
    cfg.mkdir(parents=True, exist_ok=True)
    for name in ("tracks", "cars"):
        (path / "content" / name).mkdir(parents=True, exist_ok=True)
    created = []
    # AssettoServer refuse de démarrer si le mot de passe administrateur est vide.
    password = f"ADMIN_PASSWORD={secrets.token_hex(12)}"
    server_cfg = SERVER_CFG.replace("ADMIN_PASSWORD=", password)
    for name, content in (("server_cfg.ini", server_cfg), ("entry_list.ini", ENTRY_LIST)):
        target = cfg / name
        if not target.exists():
            target.write_text(content, encoding="utf-8", newline="\n")
            created.append(f"cfg/{name}")
    return created


def verify_executable(executable: Path) -> None:
    """Lance l'exécutable avec --help pour prouver qu'il fonctionne ici."""
    try:
        result = subprocess.run(
            [str(executable), "--help"],
            cwd=executable.parent,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=60,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise InstallError("AssettoServer ne répond pas au test de démarrage.") from exc
    except OSError as exc:
        raise InstallError(f"AssettoServer ne peut pas être exécuté : {exc}") from exc
    output = (result.stdout + result.stderr).decode("utf-8", errors="replace")
    if "--preset" not in output:
        detail = output.strip()[-400:] or f"code de sortie {result.returncode}"
        raise InstallError(f"Le test de démarrage d'AssettoServer a échoué : {detail}")


def _is_user_file(relative: str) -> bool:
    return relative.split("/", 1)[0].lower() in USER_DIRS


def apply_files(
    staging: Path, target: Path, files: list[str], obsolete: list[str], rollback: Path
) -> int:
    """Remplace les fichiers du programme et annule tout en cas d'échec."""
    # Tous les chemins sont validés avant le premier déplacement.
    for relative in [*files, *obsolete]:
        safe_join(target, relative)
    saved: list[str] = []
    created: list[str] = []
    try:
        for relative in [*files, *obsolete]:
            current = safe_join(target, relative)
            if current.is_file():
                keep = rollback / relative
                keep.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(current, keep)
                saved.append(relative)
        for relative in files:
            destination = safe_join(target, relative)
            destination.parent.mkdir(parents=True, exist_ok=True)
            created.append(relative)
            shutil.copy2(staging / relative, destination)
    except OSError as exc:
        for relative in created:
            (target / relative).unlink(missing_ok=True)
        for relative in saved:
            shutil.move(rollback / relative, target / relative)
        raise InstallError(f"Copie impossible, état précédent restauré : {exc}") from exc
    return len(files)


class Installer:
    """Orchestre les étapes d'installation."""

    def __init__(
        self,
        system: SystemInfo,
        *,
        download: Callable[..., bool] = download_asset,
        verify: Callable[[Path], None] = verify_executable,
        min_free: int = MIN_FREE_BYTES,
    ) -> None:
        self._min_free = min_free
        self._system = system
        self._download = download
        self._verify = verify

    def run(
        self,
        target: str | Path,
        release: Release,
        mode: InstallMode = InstallMode.INSTALL,
        *,
        backup: BackupHook | None = None,
        is_running: Callable[[Path], bool] = lambda _path: False,
        on_progress: ProgressCallback = lambda _progress: None,
    ) -> InstallResult:
        """Exécute l'opération demandée et renvoie son bilan."""

        def report(step: str, message: str, percent: int) -> None:
            on_progress(Progress(step, message, percent))

        report("system", f"Système : {self._system.os_label} ({self._system.arch})", 2)
        asset = select_asset(release, self._system.os, self._system.arch)
        path = validate_install_dir(target)
        self._check_target(path, mode, backup, is_running)

        report("disk", "Vérification de l'espace disque", 5)
        needed = max(self._min_free, asset.size * 6)
        available = free_space(path)
        if available < needed:
            raise InstallError(
                f"Espace disque insuffisant : {needed // 1024**2} Mio nécessaires, "
                f"{available // 1024**2} Mio disponibles."
            )

        existed = path.exists()
        try:
            path.mkdir(parents=True, exist_ok=True)
            # Même disque que la cible, pour des déplacements rapides et sûrs.
            workdir = Path(tempfile.mkdtemp(prefix=".asm-", dir=path))
        except OSError as exc:
            raise InstallError(f"Écriture impossible dans {path} : {exc}") from exc
        try:
            result = self._install(path, workdir, release, asset, mode, backup, report)
        except BaseException:
            shutil.rmtree(workdir, ignore_errors=True)
            if not existed:
                shutil.rmtree(path, ignore_errors=True)
            raise
        shutil.rmtree(workdir, ignore_errors=True)
        report("done", f"AssettoServer {release.tag} est prêt", 100)
        return result

    @staticmethod
    def _check_target(
        path: Path,
        mode: InstallMode,
        backup: BackupHook | None,
        is_running: Callable[[Path], bool],
    ) -> None:
        if mode is InstallMode.INSTALL:
            if path.exists() and any(path.iterdir()):
                raise ConflictError("Le dossier choisi n'est pas vide.")
            return
        if find_executable(path) is None:
            raise ConflictError("Aucune installation d'AssettoServer dans ce dossier.")
        if is_running(path):
            raise ConflictError("Arrêtez le serveur avant de modifier son installation.")
        if backup is None:
            raise InstallError("Une sauvegarde préalable est obligatoire pour cette opération.")

    def _install(self, path, workdir, release, asset, mode, backup, report) -> InstallResult:
        archive = workdir / asset.name
        report("download", f"Téléchargement de {asset.name}", 8)

        def downloading(received: int, total: int) -> None:
            megabytes = f"{received // 1024**2} / {total // 1024**2} Mio"
            report("download", megabytes, 8 + received * 52 // max(total, 1))

        verified = self._download(asset, archive, downloading)
        integrity = (
            "Somme de contrôle SHA-256 vérifiée"
            if verified
            else "Taille vérifiée ; aucune somme de contrôle n'est publiée pour cette version"
        )
        report("integrity", integrity, 62)

        staging = workdir / "staging"
        extracted = extract_archive(
            archive,
            staging,
            on_progress=lambda n, total: report(
                "extract", f"Extraction : {n} / {total} fichiers", 62 + n * 18 // total
            ),
        )
        executable = staging / EXECUTABLES[self._system.os]
        if not executable.is_file():
            raise InstallError(f"L'archive ne contient pas {executable.name}.")
        if self._system.os != "windows":
            executable.chmod(0o755)

        report("verify", "Test de l'exécutable", 82)
        self._verify(executable)

        if mode is not InstallMode.INSTALL:
            report("backup", "Sauvegarde de l'installation", 86)
            backup(path)

        report("copy", "Mise en place des fichiers", 90)
        files = [f for f in extracted if not (_is_user_file(f) and (path / f).exists())]
        if mode is InstallMode.REPAIR:
            files = [
                f
                for f in files
                if not (path / f).is_file()
                or not filecmp.cmp(staging / f, path / f, shallow=False)
            ]
        previous = read_marker(path).get("files", [])
        obsolete = [
            f for f in previous if isinstance(f, str) and not (f in extracted or _is_user_file(f))
        ]
        changed = apply_files(staging, path, files, obsolete, workdir / "rollback")

        report("config", "Création de la configuration initiale", 96)
        write_initial_config(path)
        marker = {
            "version": release.tag,
            "asset": asset.name,
            "installed_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "files": [f for f in extracted if not _is_user_file(f)],
        }
        (path / MARKER).write_text(json.dumps(marker, indent=2), encoding="utf-8")
        return InstallResult(str(path), release.tag, verified, changed)
