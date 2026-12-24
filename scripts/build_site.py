"""Construit la vitrine, la documentation et la démo en fichiers statiques.

Utilisation : python scripts/build_site.py [dossier]
Dossier par défaut : dist/site. L'adresse publique se change avec SITE_URL.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

import markdown
from jinja2 import Environment
from markupsafe import Markup

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = "https://xenoxzoff.github.io/AssettoCorsaHub/"
SOURCE_URL = "https://github.com/XenoXzOFF/AssettoCorsaHub/blob/main/"
ORDER = (
    "index",
    "installation",
    "configuration",
    "assettoserver-installation",
    "server-management",
    "ai-traffic",
    "config-editors",
    "backups",
    "security",
    "troubleshooting",
    "faq",
    "development",
    "contributing",
    "api",
)
DEMO_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
    "connect-src 'none'; base-uri 'none'; form-action 'none'"
)


def slugify(value: str, _separator: str = "-") -> str:
    """Produit les mêmes ancres que GitHub."""
    return re.sub(r"[^\w\- ]", "", value.lower()).replace(" ", "-")


def _site_link(match: re.Match) -> str:
    """Adapte les liens Markdown relatifs au site publié."""
    link = match[1]
    if link.startswith(("http", "#", "../assets/")):
        return match[0]
    if link.startswith("../"):
        return f'href="{SOURCE_URL}{link[3:]}"'
    return f'href="{re.sub(r"[.]md(?=#|$)", ".html", link)}"'


def build_docs(target: Path, base_url: str) -> None:
    sources = {name: (ROOT / "docs" / f"{name}.md").read_text("utf-8") for name in ORDER}
    pages = [
        {"url": f"{name}.html", "title": text.splitlines()[0].removeprefix("# ")}
        for name, text in sources.items()
    ]
    pages[0]["title"] = "Accueil"
    template = Environment(autoescape=True).from_string(
        (ROOT / "site" / "doc.html").read_text("utf-8")
    )
    target.mkdir(parents=True)
    for page, text in zip(pages, sources.values(), strict=True):
        html = markdown.markdown(
            text,
            extensions=["tables", "fenced_code", "sane_lists", "toc"],
            extension_configs={"toc": {"slugify": slugify}},
        )
        html = re.sub(r'href="([^"]+)"', _site_link, html)
        html = html.replace("<table>", '<div class="table"><table>')
        html = html.replace("</table>", "</table></div>")
        output = template.render(
            title=page["title"],
            current=page["url"],
            pages=pages,
            base_url=base_url,
            content=Markup(html),
        )
        (target / page["url"]).write_text(output, encoding="utf-8")


def build_demo(target: Path) -> None:
    """Copie l'interface réelle et remplace son unique accès au réseau."""
    shutil.copytree(ROOT / "app" / "static", target / "static")
    shutil.copy(ROOT / "demo" / "api.js", target / "static" / "js" / "api.js")
    shutil.copy(ROOT / "demo" / "demo_data" / "state.js", target / "static" / "js" / "demo-data.js")
    page = (ROOT / "app" / "templates" / "index.html").read_text("utf-8")
    page = page.replace("/static/", "static/").replace("{{ version }}", "demo")
    page = re.sub(r"\{\{.*?\}\}", "1", page)
    csp = f'<meta http-equiv="Content-Security-Policy" content="{DEMO_CSP}">'
    page = page.replace('<meta charset="utf-8">', f'<meta charset="utf-8">\n  {csp}')
    page = page.replace("<title>", "<title>Démo · ")
    (target / "index.html").write_text(page, encoding="utf-8")


def build(target: Path, base_url: str = DEFAULT_URL) -> None:
    """Reconstruit le site complet dans un dossier dédié."""
    if target.exists():
        # Évite d'effacer par erreur un dossier qui ne vient pas de ce script.
        if any(target.iterdir()) and not (target / ".nojekyll").is_file():
            raise SystemExit(f"{target} n'est pas vide et n'a pas été créé par ce script.")
        shutil.rmtree(target)
    target.mkdir(parents=True)
    (target / ".nojekyll").touch()
    version = (ROOT / "VERSION").read_text("utf-8").strip()
    home = (ROOT / "site" / "index.html").read_text("utf-8")
    home = home.replace("@BASE_URL@", base_url).replace("@VERSION@", version)
    (target / "index.html").write_text(home, encoding="utf-8")
    shutil.copy(ROOT / "site" / "style.css", target)
    shutil.copy(ROOT / "app" / "static" / "img" / "favicon.svg", target)
    shutil.copytree(ROOT / "assets", target / "assets")
    build_docs(target / "docs", base_url)
    build_demo(target / "demo")
    urls = ["", "demo/", *(f"docs/{name}.html" for name in ORDER)]
    entries = "".join(f"<url><loc>{base_url}{url}</loc></url>" for url in urls)
    (target / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{entries}</urlset>\n',
        encoding="utf-8",
    )


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        print(__doc__)
        return 2
    target = Path(argv[0]) if argv else ROOT / "dist" / "site"
    build(target.resolve(), os.environ.get("SITE_URL", DEFAULT_URL).rstrip("/") + "/")
    print(f"Site construit : {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
