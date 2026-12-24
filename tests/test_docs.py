"""La documentation reste cohérente avec le dépôt et l'API."""

import re
from pathlib import Path

from app import __version__
from app.core.config import Settings
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]


def anchors(page: Path) -> set[str]:
    """Ancres produites par GitHub pour les titres d'une page."""
    titles = re.findall(r"^#+ (.+)$", page.read_text("utf-8"), flags=re.MULTILINE)
    return {re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-") for title in titles}


def broken_link(page: Path, link: str) -> bool:
    name, _, anchor = link.partition("#")
    target = (page.parent / name).resolve() if name else page
    return not target.exists() or bool(anchor and anchor not in anchors(target))


def test_internal_links_are_valid():
    pattern = re.compile(r'(?:\]\(|src=")(?!https?:)([^)"\s]+)')
    links = [(page, link) for page in PAGES for link in pattern.findall(page.read_text("utf-8"))]
    assert len(links) > 40
    assert [(p.name, link) for p, link in links if broken_link(p, link)] == []


def test_every_route_is_documented(tmp_path):
    documented = (ROOT / "docs" / "api.md").read_text("utf-8")
    paths = create_app(Settings(data_dir=tmp_path, simulation=True)).openapi()["paths"]
    routes = [f"`{verb.upper()} {path}`" for path, verbs in paths.items() for verb in verbs]
    expected = [route.replace("{installation_id}", "{id}") for route in routes]
    assert [route for route in expected if route not in documented] == []


def test_environment_variables_and_version_are_documented():
    source = (ROOT / "app" / "core" / "config.py").read_text("utf-8")
    names = set(re.findall(r'"(ASM_[A-Z_]+)"', source))
    readme = (ROOT / "README.md").read_text("utf-8")
    guide = (ROOT / "docs" / "configuration.md").read_text("utf-8")
    assert names and all(name in text for name in names for text in (readme, guide))
    assert f"version-{__version__}-" in readme
