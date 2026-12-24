"""Site statique, workflows, services et notes de version."""

import importlib.util
import json
import plistlib
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load(path: str):
    """Charge un script du dossier scripts, qui n'est pas un paquet."""
    spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    target = tmp_path_factory.mktemp("site") / "out"
    load("scripts/build_site.py").build(target, "https://exemple.org/")
    return target


def test_site_links_exist(site):
    pattern = re.compile(r'(?:href|src)="(?!https?:|data:|#)([^"#?]+)')
    checked = 0
    for page in site.rglob("*.html"):
        for link in pattern.findall(page.read_text("utf-8")):
            assert (page.parent / link).exists(), f"{page.relative_to(site)} : {link}"
            checked += 1
    assert checked > 100


def test_all_docs_are_published(site):
    names = {path.stem for path in (ROOT / "docs").glob("*.md")}
    assert {path.stem for path in (site / "docs").glob("*.html")} == names
    assert "@BASE_URL@" not in (site / "index.html").read_text("utf-8")


def test_demo_cannot_reach_a_backend(site):
    script = (site / "demo/static/js/api.js").read_text("utf-8")
    assert not re.search(r"\b(fetch|EventSource|XMLHttpRequest|WebSocket)\b", script)
    assert "connect-src 'none'" in (site / "demo/index.html").read_text("utf-8")


def test_demo_contains_every_guide(site):
    text = (site / "demo/static/js/demo-docs-data.js").read_text("utf-8")
    guides = json.loads(text.removeprefix("export const guides = ").rstrip(";\n"))
    pages = {guide["name"]: guide["html"] for guide in guides}
    assert set(pages) == {path.stem for path in (ROOT / "docs").glob("*.md")}
    checked = 0
    for name, html in pages.items():
        for target, anchor in re.findall(r'href="#/docs/([\w-]+)(?:/([^"]+))?"', html):
            assert target in pages, f"{name} : {target}"
            assert not anchor or f'id="{anchor}"' in pages[target], f"{name} : {anchor}"
            checked += 1
        assert ".md" not in "".join(re.findall(r'href="(#[^"]*)"', html))
        # La démo interdit les styles en ligne.
        assert "style=" not in html, name
    assert checked >= 20


def test_every_page_has_a_copyright(site):
    for page in [site / "index.html", *(site / "docs").glob("*.html")]:
        assert "© 2026 XenoXzOFF" in page.read_text("utf-8"), page.name
    assert "© 2026 XenoXzOFF" in (site / "demo/static/js/main.js").read_text("utf-8")


def test_demo_api_has_the_same_exports(site):
    pattern = re.compile(r"export (?:async )?(?:function|const) (\w+)")
    real = (ROOT / "app/static/js/api.js").read_text("utf-8")
    demo = (ROOT / "demo/api.js").read_text("utf-8")
    assert set(pattern.findall(real)) == set(pattern.findall(demo))


def test_build_refuses_a_foreign_folder(tmp_path):
    (tmp_path / "photo.jpg").write_text("x")
    with pytest.raises(SystemExit):
        load("scripts/build_site.py").build(tmp_path)
    assert (tmp_path / "photo.jpg").exists()


def test_github_files_are_valid_yaml():
    files = list((ROOT / ".github").rglob("*.yml"))
    assert len(files) >= 6
    for path in files:
        content = yaml.safe_load(path.read_text("utf-8"))
        assert "jobs" in content or "body" in content, path.name


def test_service_templates():
    agent = plistlib.loads((ROOT / "packaging/launchd/assettoserver-manager.plist").read_bytes())
    assert agent["ProgramArguments"][1:] == ["-m", "app", "--supervise"]
    unit = (ROOT / "packaging/systemd/assettoserver-manager.service").read_text("utf-8")
    assert "KillMode=process" in unit and "@ROOT@" in unit
    system = (ROOT / "packaging/systemd/assettoserver-manager-system.service").read_text("utf-8")
    assert "KillMode=process" in system and "User=@USER@" in system


def test_release_notes():
    notes = load("scripts/dev/release_notes.py").release_notes
    changelog = "# Journal\n\n## [1.1.0]\n\n- Neuf\n\n## [1.0.0]\n\n- Ancien\n"
    assert notes("v1.1.0", changelog, "1.1.0") == "- Neuf"
    with pytest.raises(SystemExit):
        notes("v1.0.0", changelog, "1.1.0")
    with pytest.raises(SystemExit):
        notes("v2.0.0", changelog, "2.0.0")


def test_release_notes_exist_for_current_version():
    version = (ROOT / "VERSION").read_text("utf-8").strip()
    changelog = (ROOT / "CHANGELOG.md").read_text("utf-8")
    assert load("scripts/dev/release_notes.py").release_notes(f"v{version}", changelog, version)
