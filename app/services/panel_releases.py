"""Versions publiées du panel, et règles de retour à une version antérieure."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.core.errors import ConflictError, DownloadError
from app.services.downloader import ProgressCallback, download_asset
from app.services.releases import Asset

REPOSITORY = "XenoXzOFF/AssettoCorsaHub"
API_URL = f"https://api.github.com/repos/{REPOSITORY}/releases"
DOWNLOAD_PREFIX = f"https://github.com/{REPOSITORY}/releases/download/"
_TAG = re.compile(r"v(\d+)\.(\d+)\.(\d+)")
# Ligne à placer dans les notes d'une version pour interdire d'en redescendre.
_BLOCK = re.compile(
    r"^[\s>*-]*retour arri[èe]re\s*:\s*bloqu[ée]\W*(.*)$", re.IGNORECASE | re.MULTILINE
)


@dataclass(frozen=True)
class PanelRelease:
    tag: str
    published_at: str
    notes: str
    page_url: str
    asset: Asset | None
    blocked: str | None


def number(tag: str) -> tuple[int, ...]:
    """Numéro comparable d'une version « v1.2.3 » ou « 1.2.3 »."""
    match = _TAG.fullmatch(tag if tag.startswith("v") else f"v{tag}")
    if not match:
        raise DownloadError("Numéro de version du panel invalide.")
    return tuple(int(part) for part in match.groups())


def rollback_block(notes: str) -> str | None:
    """Motif du blocage annoncé dans les notes, ou None."""
    match = _BLOCK.search(notes)
    return (match[1].strip() or "bloqué par cette version") if match else None


def parse_release(data: dict) -> PanelRelease | None:
    """Ignore les brouillons, préversions et étiquettes inattendues."""
    tag = str(data.get("tag_name", ""))
    if data.get("draft") or data.get("prerelease") or not _TAG.fullmatch(tag):
        return None
    expected = f"assettoserver-manager-{tag[1:]}.zip"
    asset = None
    for item in data.get("assets", []):
        digest = item.get("digest") or ""
        url = item.get("browser_download_url", "")
        # Sans somme de contrôle, la version n'est pas installable.
        trusted = digest.startswith("sha256:") and url.startswith(DOWNLOAD_PREFIX)
        if item.get("name") == expected and trusted:
            asset = Asset(expected, url, int(item["size"]), digest.removeprefix("sha256:"))
    notes = data.get("body") or ""
    return PanelRelease(
        tag=tag,
        published_at=data.get("published_at") or "",
        notes=notes,
        page_url=data.get("html_url") or "",
        asset=asset,
        blocked=rollback_block(notes),
    )


def refusal(releases: list[PanelRelease], current: str, target: str) -> str | None:
    """Raison d'interdire le passage de current à target, ou None."""
    now, wanted = number(current), number(target)
    for release in releases:
        if release.blocked and wanted < number(release.tag) <= now:
            return f"{release.tag} interdit le retour en arrière : {release.blocked}"
    return None


def choose(releases: list[PanelRelease], current: str, tag: str) -> PanelRelease:
    """Version demandée, après contrôle de son existence et des blocages."""
    for release in releases:
        if release.tag == tag:
            if reason := refusal(releases, current, tag):
                raise ConflictError(reason)
            return release
    raise DownloadError(f"La version {tag} du panel n'existe pas.")


class PanelCatalog:
    """Lecture des versions publiées sur GitHub."""

    def __init__(self, client: httpx.Client | None = None) -> None:
        headers = {
            "User-Agent": "AssettoServer-Manager",
            "Accept": "application/vnd.github+json",
        }
        self._client = client or httpx.Client(timeout=30, headers=headers)

    def list(self) -> list[PanelRelease]:
        """Versions de la plus récente à la plus ancienne."""
        try:
            response = self._client.get(API_URL, params={"per_page": 100})
        except httpx.HTTPError as exc:
            raise DownloadError(f"GitHub est injoignable : {exc}") from exc
        if response.status_code in (403, 429):
            raise DownloadError("Limite de requêtes GitHub atteinte, réessayez plus tard.")
        if response.is_error:
            raise DownloadError(f"GitHub a répondu avec le code {response.status_code}.")
        found = [release for item in response.json() if (release := parse_release(item))]
        return sorted(found, key=lambda release: number(release.tag), reverse=True)

    def download(self, release: PanelRelease, target: Path, progress: ProgressCallback) -> None:
        if release.asset is None:
            raise DownloadError(f"{release.tag} ne contient pas d'archive vérifiable.")
        download_asset(release.asset, target, progress, prefix=DOWNLOAD_PREFIX)
