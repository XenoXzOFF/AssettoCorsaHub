"""Catalogue des versions officielles d'AssettoServer publiées sur GitHub."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

import httpx

from app.core.errors import DownloadError, UnsupportedPlatformError

REPOSITORY = "compujuckel/AssettoServer"
API_URL = f"https://api.github.com/repos/{REPOSITORY}/releases"
DOWNLOAD_PREFIX = f"https://github.com/{REPOSITORY}/releases/download/"
_TAG = re.compile(r"^v?\d+(\.\d+)*([-+.][0-9A-Za-z.-]+)?$")

# Archives réellement publiées par le projet officiel.
_ASSETS = {
    ("linux", "x64"): "assetto-server-linux-x64.tar.gz",
    ("linux", "arm64"): "assetto-server-linux-arm64.tar.gz",
    ("windows", "x64"): "assetto-server-win-x64.zip",
    # Windows 11 ARM64 exécute les programmes x64 par émulation.
    ("windows", "arm64"): "assetto-server-win-x64.zip",
}


@dataclass(frozen=True)
class Asset:
    name: str
    url: str
    size: int
    sha256: str | None


@dataclass(frozen=True)
class Release:
    tag: str
    prerelease: bool
    published_at: str
    page_url: str
    assets: tuple[Asset, ...]

    def to_dict(self) -> dict:
        return asdict(self)


def asset_name_for(os_name: str, arch: str) -> str:
    """Nom de l'archive adaptée, ou explication si elle n'existe pas."""
    name = _ASSETS.get((os_name, arch))
    if name:
        return name
    if os_name == "macos":
        raise UnsupportedPlatformError(
            "AssettoServer ne publie pas de version macOS. Le panel fonctionne sur ce Mac, mais "
            "le serveur doit tourner sous Linux, dans une machine virtuelle ou un hébergement."
        )
    raise UnsupportedPlatformError(
        f"Aucune archive officielle d'AssettoServer pour {os_name} ({arch}). "
        "Systèmes pris en charge : Windows x64, Linux x64 et Linux ARM64."
    )


def parse_release(data: dict) -> Release:
    """Convertit la réponse GitHub en écartant toute URL non officielle."""
    assets = []
    for item in data.get("assets", []):
        url = item.get("browser_download_url", "")
        if not url.startswith(DOWNLOAD_PREFIX):
            continue
        digest = item.get("digest") or ""
        assets.append(
            Asset(
                name=item["name"],
                url=url,
                size=int(item["size"]),
                sha256=digest.removeprefix("sha256:") if digest.startswith("sha256:") else None,
            )
        )
    return Release(
        tag=data["tag_name"],
        prerelease=bool(data.get("prerelease")),
        published_at=data.get("published_at") or "",
        page_url=data.get("html_url") or "",
        assets=tuple(assets),
    )


def select_asset(release: Release, os_name: str, arch: str) -> Asset:
    """Choisit dans une version l'archive adaptée au système."""
    expected = asset_name_for(os_name, arch)
    for asset in release.assets:
        if asset.name == expected:
            return asset
    raise UnsupportedPlatformError(f"La version {release.tag} ne contient pas {expected}.")


class ReleaseCatalog:
    """Accès en lecture à l'API publique de GitHub."""

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(
            timeout=30,
            headers={
                "User-Agent": "AssettoServer-Manager",
                "Accept": "application/vnd.github+json",
            },
        )

    def _get(self, url: str, **params: int):
        try:
            response = self._client.get(url, params=params)
        except httpx.HTTPError as exc:
            raise DownloadError(f"GitHub est injoignable : {exc}") from exc
        if response.status_code == 404:
            raise DownloadError("Cette version d'AssettoServer n'existe pas.")
        if response.status_code in (403, 429):
            raise DownloadError("Limite de requêtes GitHub atteinte, réessayez plus tard.")
        if response.is_error:
            raise DownloadError(f"GitHub a répondu avec le code {response.status_code}.")
        return response.json()

    def latest_stable(self) -> Release:
        return parse_release(self._get(f"{API_URL}/latest"))

    def list(self, limit: int = 30) -> list[Release]:
        items = self._get(API_URL, per_page=max(1, min(limit, 100)))
        return [parse_release(item) for item in items if not item.get("draft")]

    def by_tag(self, tag: str) -> Release:
        if not _TAG.fullmatch(tag):
            raise DownloadError("Numéro de version invalide.")
        return parse_release(self._get(f"{API_URL}/tags/{tag}"))
