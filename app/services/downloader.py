"""Téléchargement contrôlé des archives officielles."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

from app.core.errors import DownloadError
from app.services.releases import DOWNLOAD_PREFIX, Asset

MAX_REDIRECTS = 5
ProgressCallback = Callable[[int, int], None]


def _is_trusted(url: str) -> bool:
    """N'accepte que GitHub et son hébergement de fichiers, en HTTPS."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    return parts.scheme == "https" and (
        host == "github.com" or host.endswith(".githubusercontent.com")
    )


def download_asset(
    asset: Asset,
    destination: Path,
    on_progress: ProgressCallback | None = None,
    client: httpx.Client | None = None,
    *,
    prefix: str = DOWNLOAD_PREFIX,
) -> bool:
    """Télécharge une archive et contrôle sa taille puis son SHA-256.

    Renvoie True si une somme de contrôle officielle a été vérifiée, False si
    le projet n'en publie pas pour cette version.
    """
    if not asset.url.startswith(prefix):
        raise DownloadError("L'adresse de téléchargement n'est pas officielle.")
    owned = client is None
    http = client or httpx.Client(timeout=60, headers={"User-Agent": "AssettoServer-Manager"})
    partial = destination.with_name(destination.name + ".part")
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        digest = _stream(http, asset, partial, on_progress)
        if asset.sha256 and digest != asset.sha256.lower():
            raise DownloadError("Somme de contrôle SHA-256 incorrecte : archive rejetée.")
        partial.replace(destination)
    except httpx.HTTPError as exc:
        raise DownloadError(f"Téléchargement interrompu : {exc}") from exc
    finally:
        partial.unlink(missing_ok=True)
        if owned:
            http.close()
    return asset.sha256 is not None


def _stream(
    http: httpx.Client, asset: Asset, partial: Path, on_progress: ProgressCallback | None
) -> str:
    """Suit les redirections de confiance et écrit le fichier au fil de l'eau."""
    url = asset.url
    for _ in range(MAX_REDIRECTS + 1):
        if not _is_trusted(url):
            raise DownloadError("Redirection vers un serveur non autorisé.")
        with http.stream("GET", url, follow_redirects=False) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers["location"])
                continue
            if response.status_code != 200:
                raise DownloadError(f"Le serveur a répondu avec le code {response.status_code}.")
            digest = hashlib.sha256()
            received = 0
            with partial.open("wb") as output:
                for chunk in response.iter_bytes(256 * 1024):
                    received += len(chunk)
                    if received > asset.size:
                        raise DownloadError("Fichier plus volumineux qu'annoncé : rejeté.")
                    digest.update(chunk)
                    output.write(chunk)
                    if on_progress:
                        on_progress(received, asset.size)
            if received != asset.size:
                raise DownloadError(f"Fichier incomplet : {received} octets sur {asset.size}.")
            return digest.hexdigest()
    raise DownloadError("Trop de redirections pendant le téléchargement.")
