"""Contenu proposé aux joueurs par « Install missing content ».

AssettoServer annonce les liens de cfg/cm_content/content.json, sans héberger
de fichier. Un lien saisi est utilisé tel quel ; sans lien, le panel crée un
ZIP depuis les fichiers du serveur et le sert sur un port public séparé.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import socket
import threading
import zipfile
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote, urlsplit

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.routing import Route

from app.core.database import Database
from app.core.errors import ConflictError, PanelError
from app.core.files import atomic_write, read_text
from app.core.paths import safe_join
from app.services.content import KINDS
from app.services.ini import IniDocument
from app.services.installer import Progress
from app.services.traffic import list_cars

logger = logging.getLogger("asm.downloads")
DEFAULT_PORT = 8421
_LINKS = Path("cfg") / "cm_content" / "content.json"
_ADDRESS = re.compile(r"[A-Za-z0-9.-]{1,253}|\[[0-9A-Fa-f:]+\]")
# Contenu livré avec le jeu : les joueurs l'ont déjà, et il ne se redistribue pas.
_ORIGINAL = {
    "tracks": {"drift", "imola", "magione", "monza", "mugello", "spa", "trento-bondone"},
    "cars": {
        *("abarth500", "abarth500_s1", "alfa_romeo_giulietta_qv", "alfa_romeo_giulietta_qv_le"),
        *("bmw_1m", "bmw_1m_s3", "bmw_m3_e30", "bmw_m3_e30_drift", "bmw_m3_e30_dtm"),
        *("bmw_m3_e30_gra", "bmw_m3_e30_s1", "bmw_m3_e92", "bmw_m3_e92_drift", "bmw_m3_e92_s1"),
        *("bmw_m3_gt2", "bmw_z4", "bmw_z4_drift", "bmw_z4_gt3", "bmw_z4_s1", "ferrari_312t"),
        *("ferrari_458", "ferrari_458_gt2", "ferrari_458_s3", "ferrari_599xxevo", "ferrari_f40"),
        *("ferrari_f40_s3", "ferrari_laferrari", "ktm_xbow_r", "lotus_2_eleven"),
        *("lotus_2_eleven_gt4", "lotus_49", "lotus_98t", "lotus_elise_sc", "lotus_elise_sc_s1"),
        *("lotus_elise_sc_s2", "lotus_evora_gtc", "lotus_evora_gte", "lotus_evora_gte_carbon"),
        *("lotus_evora_gx", "lotus_evora_s", "lotus_evora_s_s2", "lotus_exige_240"),
        *("lotus_exige_240_s3", "lotus_exige_s", "lotus_exige_s_roadster", "lotus_exige_scura"),
        *("lotus_exos_125", "lotus_exos_125_s1", "mclaren_mp412c", "mclaren_mp412c_gt3"),
        *("mercedes_sls", "mercedes_sls_gt3", "p4-5_2011", "pagani_huayra", "pagani_zonda_r"),
        *("shelby_cobra_427sc", "tatuusfa1"),
    },
}


def used_content(root: Path) -> tuple[list[str], str | None]:
    """Voitures actives et circuit choisis dans la configuration."""

    def read(name: str) -> str:
        path = root / "cfg" / name
        return read_text(path) if path.is_file() else ""

    entries = [car for car in list_cars(read("entry_list.ini")) if car["enabled"]]
    models = sorted({car["values"].get("MODEL", "").strip() for car in entries} - {""})
    track = IniDocument(read("server_cfg.ini")).get("SERVER", "TRACK") or ""
    # Un circuit CSP s'écrit « csp/2144/../nom_du_circuit ».
    return models, track.replace("\\", "/").rstrip("/").rpartition("/")[2] or None


def read_links(root: Path) -> dict:
    path = root / _LINKS
    if not path.is_file():
        return {}
    try:
        data = json.loads(read_text(path))
    except ValueError as exc:
        raise PanelError("cfg/cm_content/content.json n'est pas un JSON valide.") from exc
    if not isinstance(data, dict):
        raise PanelError("cfg/cm_content/content.json doit contenir un objet JSON.")
    return data


def check_link(url: str) -> str:
    """Accepte uniquement une adresse HTTP ou HTTPS complète."""
    url = url.strip()
    try:
        parts = urlsplit(url)
        valid = parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        valid = False
    if not valid or len(url) > 2000 or any(ord(char) <= 32 for char in url):
        raise PanelError(f"Lien invalide : {url[:80]}")
    return url


def _files(folder: Path) -> list[Path]:
    found = []
    for current, _directories, names in os.walk(folder, followlinks=False):
        found += [Path(current) / name for name in names]
    return sorted(path for path in found if path.is_file() and not path.is_symlink())


class ContentHost:
    """Sert les ZIP créés par le panel, en lecture seule et rien d'autre."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.error: str | None = None
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    async def _send(self, request: Request) -> Response:
        kind, name = request.path_params["kind"], request.path_params["name"]
        folder = self.folder / str(request.path_params["owner"]) / kind
        if kind in KINDS and name.endswith(".zip") and folder.is_dir():
            # Le nom vient de la liste du dossier, jamais de la requête.
            for item in folder.iterdir():
                if item.name == name and item.is_file():
                    return FileResponse(item, media_type="application/zip", filename=name)
        return PlainTextResponse("Fichier introuvable.", status_code=404)

    def start(self, port: int) -> None:
        self.stop()
        self.error = None
        try:
            listener = socket.create_server(("", port))
        except OSError as exc:
            self.error = f"Le port {port} n'est pas disponible : {exc.strerror}."
            logger.error(self.error)
            return
        route = Route("/contenu/{owner:int}/{kind}/{name}", self._send, methods=["GET"])
        config = uvicorn.Config(
            Starlette(routes=[route]),
            log_level="warning",
            server_header=False,
            limit_concurrency=100,
            timeout_graceful_shutdown=2,
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._server.run, args=([listener],), daemon=True, name="content-host"
        )
        self._thread.start()

    def stop(self) -> None:
        if self._server and self._thread:
            self._server.should_exit = True
            self._thread.join(5)
        self._server = self._thread = None


class Downloads:
    """Liens de téléchargement d'un serveur et réglages de l'hébergement."""

    def __init__(self, database: Database, folder: Path) -> None:
        self._db = database
        self.folder = folder
        self.host = ContentHost(folder)

    # --- Hébergement --------------------------------------------------------

    def settings(self) -> dict:
        return {
            "enabled": self._db.get_setting("downloads:enabled") == "1",
            "port": int(self._db.get_setting("downloads:port") or DEFAULT_PORT),
            "address": self._db.get_setting("downloads:address") or "",
            "running": self.host.running,
            "error": self.host.error,
        }

    def configure(self, enabled: bool, port: int, address: str) -> dict:
        """Enregistre l'adresse publique puis ouvre ou ferme le port."""
        address = address.strip().rstrip("/")
        if address.startswith(("http://", "https://")):
            check_link(address)
        elif address and not _ADDRESS.fullmatch(address):
            raise PanelError("Adresse publique invalide : indiquez un domaine ou une adresse IP.")
        if enabled and not address:
            raise PanelError("Indiquez l'adresse publique que les joueurs peuvent joindre.")
        self._db.set_setting("downloads:enabled", "1" if enabled else "0")
        self._db.set_setting("downloads:port", str(port))
        self._db.set_setting("downloads:address", address)
        self.start()
        if self.host.error:
            raise ConflictError(self.host.error)
        return self.settings()

    def start(self) -> None:
        settings = self.settings()
        if settings["enabled"]:
            self.host.start(settings["port"])
        else:
            self.host.stop()

    def _url(self, installation_id: int, kind: str, name: str) -> str:
        settings = self.settings()
        address = settings["address"]
        if not address.startswith(("http://", "https://")):
            address = f"http://{address}:{settings['port']}"
        return f"{address}/contenu/{installation_id}/{kind}/{quote(name)}.zip"

    # --- État ---------------------------------------------------------------

    @staticmethod
    def _hosted(installation_id: int, kind: str, name: str, url: str) -> bool:
        return url.endswith(f"/contenu/{installation_id}/{kind}/{quote(name)}.zip")

    def _archive(self, installation_id: int, kind: str, name: str) -> Path:
        return safe_join(self.folder / str(installation_id) / kind, f"{name}.zip")

    @staticmethod
    def _problem(root: Path, kind: str, name: str) -> str | None:
        """Raison pour laquelle le panel ne peut pas proposer ces fichiers."""
        if name in _ORIGINAL[kind] or name.startswith("ks_"):
            return "original"
        try:
            folder = safe_join(root / "content" / kind, name)
        except PanelError:
            return "missing"
        if not folder.is_dir():
            return "missing"
        # Sans modèle 3D, il s'agit des seules données utiles au serveur.
        return None if any(folder.rglob("*.kn5")) else "incomplete"

    def _describe(self, installation_id: int, root: Path, kind: str, name: str, entry) -> dict:
        entry = entry if isinstance(entry, dict) else {}
        url = str(entry.get("url") or "")
        hosted = self._hosted(installation_id, kind, name, url)
        archive = self._archive(installation_id, kind, name)
        size = archive.stat().st_size if hosted and archive.is_file() else None
        return {
            "name": name,
            "url": "" if hosted else url,
            "version": str(entry.get("version") or ""),
            "published": bool(url) and (not hosted or size is not None),
            "size": size,
            "problem": self._problem(root, kind, name),
        }

    def describe(self, installation_id: int, root: Path) -> dict:
        links = read_links(root)
        cars, track = used_content(root)
        saved = links.get("cars") if isinstance(links.get("cars"), dict) else {}
        return {
            "cars": [
                self._describe(installation_id, root, "cars", name, saved.get(name))
                for name in cars
            ],
            "track": track
            and self._describe(installation_id, root, "tracks", track, links.get("track")),
            "hosting": self.settings(),
        }

    # --- Publication --------------------------------------------------------

    def _build(self, root: Path, kind: str, name: str, target: Path) -> None:
        """Crée le ZIP, sauf si les fichiers n'ont pas changé."""
        folder = safe_join(root / "content" / kind, name)
        files = _files(folder)
        stats = [path.stat() for path in files]
        newest = max(stat.st_mtime_ns for stat in stats)
        mark = f"{len(files)}-{sum(stat.st_size for stat in stats)}-{newest}".encode()
        if target.is_file():
            try:
                with zipfile.ZipFile(target) as archive:
                    if archive.comment == mark:
                        return
            except zipfile.BadZipFile:
                target.unlink()
        target.parent.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(target.parent).free < sum(s.st_size for s in stats) + 50 * 1024**2:
            raise PanelError("Espace disque insuffisant pour préparer les téléchargements.")
        partial = target.with_suffix(".part")
        try:
            with zipfile.ZipFile(
                partial, "w", zipfile.ZIP_DEFLATED, compresslevel=4, strict_timestamps=False
            ) as archive:
                archive.comment = mark
                for path in files:
                    relative = path.relative_to(folder).as_posix()
                    archive.write(path, f"content/{kind}/{name}/{relative}")
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)

    def publish(
        self,
        installation_id: int,
        root: Path,
        wanted: dict[str, dict],
        backup: Callable[[], object],
        progress: Callable[[Progress], None],
    ) -> dict:
        """Écrit les liens ; sans lien, prépare les fichiers du serveur.

        wanted associe « cars/nom » ou « tracks/nom » à {"url", "version"}.
        """
        links = read_links(root)
        cars, track = used_content(root)
        items = [("cars", name) for name in cars] + ([("tracks", track)] if track else [])
        saved = links.get("cars") if isinstance(links.get("cars"), dict) else {}
        hosting = self.settings()["enabled"]
        result = {"links": 0, "hosted": 0, "skipped": []}
        for index, (kind, name) in enumerate(items):
            progress(Progress("zip", f"Préparation de {name}", int(index / len(items) * 95)))
            values = wanted.get(f"{kind}/{name}") or {}
            url = values.get("url") or ""
            old = saved.get(name) if kind == "cars" else links.get("track")
            # Les clés inconnues du panel, comme « skins », sont conservées.
            entry = dict(old) if isinstance(old, dict) else {}
            entry.pop("url", None)
            entry.pop("version", None)
            if url:
                entry["url"] = check_link(url)
                result["links"] += 1
            elif hosting and self._problem(root, kind, name) is None:
                self._build(root, kind, name, self._archive(installation_id, kind, name))
                entry["url"] = self._url(installation_id, kind, name)
                result["hosted"] += 1
            else:
                result["skipped"].append(name)
            if version := (values.get("version") or "").strip():
                entry["version"] = version
            if kind == "tracks":
                links["track"] = entry
            else:
                saved[name] = entry
        links["cars"] = {name: entry for name, entry in saved.items() if entry}
        for key in ("cars", "track"):
            if not links.get(key):
                links.pop(key, None)
        backup()
        path = root / _LINKS
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, json.dumps(links, ensure_ascii=False, indent=2) + "\n")
        self._clean(installation_id, items)
        return result

    def _clean(self, installation_id: int, items: list[tuple[str, str]]) -> None:
        """Retire les archives des voitures et circuits qui ne servent plus."""
        kept = {(kind, f"{name}.zip") for kind, name in items}
        for kind in KINDS:
            for archive in (self.folder / str(installation_id) / kind).glob("*.zip"):
                if (kind, archive.name) not in kept:
                    archive.unlink(missing_ok=True)

    def forget(self, installation_id: int) -> None:
        shutil.rmtree(self.folder / str(installation_id), ignore_errors=True)
