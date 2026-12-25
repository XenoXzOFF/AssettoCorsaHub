"""Cohérence de l'interface : fichiers servis, imports et règles CSP."""

import re
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
SCRIPTS = sorted((STATIC / "js").glob("*.js"))


def test_index_and_assets_are_served(tmp_path):
    app = create_app(Settings(data_dir=tmp_path, simulation=True))
    with TestClient(app, base_url="http://localhost") as client:
        page = client.get("/")
        assert page.status_code == 200
        assert "script-src" not in page.text and "<style" not in page.text
        for asset in re.findall(r'(?:src|href)="(/static/[^"]+)"', page.text):
            response = client.get(asset)
            assert response.status_code == 200, asset
            assert response.headers["cache-control"] == "no-cache", asset


def test_imported_names_are_exported():
    exports = {
        script.name: set(
            re.findall(r"export (?:async )?(?:function|const) (\w+)", script.read_text("utf-8"))
        )
        for script in SCRIPTS
    }
    pattern = re.compile(r'import \{([^}]+)\} from "\./([\w-]+\.js)"')
    checked = 0
    for script in SCRIPTS:
        for names, source in pattern.findall(script.read_text("utf-8")):
            missing = {name.strip() for name in names.split(",")} - exports[source]
            assert not missing, f"{script.name} importe {missing} de {source}"
            checked += 1
    assert checked > 10


def test_no_inline_style_attribute():
    # La politique CSP du panel bloquerait ces styles.
    for script in SCRIPTS:
        assert not re.search(r"\bstyle:\s*[\"'`]", script.read_text("utf-8")), script.name
