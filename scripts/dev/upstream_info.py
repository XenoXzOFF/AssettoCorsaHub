"""Outil de maintenance : interroge le dépôt officiel d'AssettoServer.

Il sert à vérifier que le panel reste aligné sur le projet amont (noms
d'archives, arborescence, options de configuration). Bibliothèque standard
uniquement, lecture seule.

Utilisation :
    python scripts/dev/upstream_info.py release
    python scripts/dev/upstream_info.py tree Configuration Assets
    python scripts/dev/upstream_info.py cat AssettoServer/Program.cs
"""

from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request

REPO = "compujuckel/AssettoServer"
API = f"https://api.github.com/repos/{REPO}"
RAW = f"https://raw.githubusercontent.com/{REPO}"
HEADERS = {"User-Agent": "AssettoServer-Manager-dev"}


def fetch(url: str) -> bytes:
    """Télécharge une ressource publique et renvoie son contenu brut."""
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def show_release() -> None:
    """Affiche la dernière version stable et ses archives."""
    release = json.loads(fetch(f"{API}/releases/latest"))
    print(release["tag_name"], "publiée le", release["published_at"])
    for asset in release["assets"]:
        print(f"  {asset['name']}  {asset['size']} octets  {asset.get('digest')}")


def show_tree(keywords: list[str], ref: str = "master") -> None:
    """Liste les fichiers dont le chemin contient l'un des mots-clés."""
    tree = json.loads(fetch(f"{API}/git/trees/{ref}?recursive=1"))
    paths = [entry["path"] for entry in tree["tree"] if entry["type"] == "blob"]
    selected = [p for p in paths if not keywords or any(k in p for k in keywords)]
    print("\n".join(selected))


def show_file(path: str, ref: str = "master") -> None:
    """Affiche un fichier du dépôt officiel."""
    content = fetch(f"{RAW}/{ref}/{urllib.parse.quote(path)}")
    print(content.decode("utf-8-sig"))


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if argv[:1] == ["release"]:
        show_release()
    elif argv[:1] == ["tree"]:
        show_tree(argv[1:])
    elif argv[:1] == ["cat"] and len(argv) in (2, 3):
        show_file(*argv[1:])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
