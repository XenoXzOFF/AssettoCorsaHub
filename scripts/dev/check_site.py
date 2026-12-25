"""Contrôle le site et la démo dans un navigateur, puis crée les images.

Prérequis : pip install playwright, et Microsoft Edge ou Google Chrome.
Utilisation : python scripts/dev/check_site.py [msedge|chrome]
"""

from __future__ import annotations

import base64
import functools
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from build_site import ORDER, build  # noqa: E402
from playwright.sync_api import Browser, Page, sync_playwright  # noqa: E402

DEMO_PAGES = (
    "dashboard installations install server logs traffic config content backups settings "
    "security docs"
).split()

REVEALED = ".feature, .list, .commands, .install .table, footer"
DESCRIBE = (
    "nodes => nodes.map(n => `${n.tagName}.${n.className} haut ${n.getBoundingClientRect().top} "
    "hauteur ${n.offsetHeight} défilement ${scrollY}/${document.documentElement.scrollHeight}`)"
)


def count_hidden(page: Page) -> int:
    """Fait défiler la page entière et compte les blocs qui n'apparaissent pas."""
    height = page.evaluate("document.documentElement.scrollHeight")
    for y in range(0, height + 450, 450):
        page.evaluate("y => window.scrollTo({ top: y, behavior: 'instant' })", y)
        page.wait_for_timeout(60)
    page.wait_for_timeout(200)
    # Un bloc traversé trop vite doit apparaître dès qu'on s'arrête dessus.
    for index in reversed(range(page.locator(f":is({REVEALED}):not(.seen)").count())):
        page.locator(f":is({REVEALED}):not(.seen)").nth(index).scroll_into_view_if_needed()
        page.wait_for_timeout(500)
    return page.locator(f":is({REVEALED}):not(.seen)").count()


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args: object) -> None:
        """N'affiche pas chaque requête."""


def render_images(browser: Browser) -> None:
    """Bannière et image de partage, composées autour d'une vraie capture."""
    folder = ROOT / "assets" / "banner"
    folder.mkdir(parents=True, exist_ok=True)
    shot = (ROOT / "assets" / "screenshots" / "dashboard.png").read_bytes()
    logo = (ROOT / "app" / "static" / "img" / "favicon.svg").read_text("utf-8")
    source = f"data:image/png;base64,{base64.b64encode(shot).decode()}"
    for name, width, height in (("banner", 1280, 400), ("social", 1200, 630)):
        page = browser.new_page(viewport={"width": width, "height": height})
        page.set_content(
            f"""<style>
            body {{ margin:0; height:{height}px; overflow:hidden; background:#141415; color:#ededed;
       font-family:"Segoe UI",system-ui,sans-serif; position:relative }}
            div {{ position:absolute; left:64px; top:50%; transform:translateY(-50%); width:430px }}
            svg {{ width:72px }}
            h1 {{ font-size:46px; line-height:50px; font-weight:600; margin:20px 0 16px }}
            p {{ font-size:22px; line-height:30px; color:#a1a1a6; margin:0 }}
            img {{ position:absolute; left:550px; top:56px; width:960px; border-radius:12px;
       border:1px solid #333336 }}
            </style><div>{logo}<h1>AssettoServer Manager</h1>
            <p>Votre serveur Assetto Corsa, depuis le navigateur</p></div><img src="{source}">"""
        )
        page.wait_for_function("document.images[0].complete")
        page.screenshot(path=folder / f"{name}.png")
        page.close()


def exercise_demo(page: Page, base: str, problems: list[str]) -> None:
    """Parcourt toute la démo et essaie ses actions."""
    page.goto(f"{base}/demo/")
    page.get_by_text("DEMO – MODE SIMULATION").wait_for()
    page.get_by_role("button", name="Arrêter", exact=True).click()
    page.locator("dialog").get_by_role("button", name="Arrêter").click()
    page.wait_for_selector(".flag.stopped")
    page.get_by_role("button", name="Démarrer", exact=True).click()
    page.wait_for_selector(".flag.running")
    for name in DEMO_PAGES:
        page.evaluate("name => { location.hash = '#/' + name; }", name)
        page.wait_for_selector(f'.nav a[href="#/{name}"][aria-current]', state="attached")
        page.wait_for_selector(".page h1")
        page.wait_for_timeout(250)
        for tab in page.get_by_role("tab").all():
            tab.click()
            page.wait_for_timeout(250)
        errors = page.locator(".notice.bad:visible").all_inner_texts()
        problems.extend(f"démo {name} : {text}" for text in errors)
    page.locator(".guide-list").get_by_role("link", name="Trafic IA").click()
    page.locator(".page h1", has_text="trafic").wait_for()
    page.get_by_label("Rechercher dans les guides").fill("caddy")
    if page.locator(".guide-list a:visible").count() not in range(1, len(ORDER)):
        problems.append("démo : la recherche dans les guides ne filtre pas")
    page.evaluate("location.hash = '#/traffic'")
    page.get_by_role("button", name="Ajouter une voiture").click()
    page.locator("dialog").get_by_label("Modèle").fill("demo_bus")
    page.locator("dialog").get_by_role("button", name="Enregistrer").click()
    page.get_by_text("CAR_7", exact=True).wait_for()
    page.evaluate("location.hash = '#/install'")
    page.get_by_role("button", name="Installer", exact=True).click()
    page.get_by_text("Opération simulée terminée").wait_for()
    page.get_by_role("button", name="Fermer").click()
    page.wait_for_selector('.nav a[href="#/content"][aria-current]')


def main(argv: list[str]) -> int:
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=argv[0] if argv else "msedge")
        render_images(browser)
        site = Path(folder) / "site"
        build(site)
        handler = functools.partial(QuietHandler, directory=str(site))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="fr-FR")
        page.set_default_timeout(15_000)
        page.on("pageerror", lambda error: problems.append(f"exception : {error}"))
        page.on(
            "console",
            lambda m: m.type == "error" and problems.append(f"console : {m.text}"),
        )
        page.on(
            "request",
            lambda r: (
                r.url.startswith("http")
                and not r.url.startswith(base)
                and problems.append(f"requête externe : {r.url}")
            ),
        )
        page.on(
            "response",
            lambda r: r.status >= 400 and problems.append(f"{r.status} : {r.url}"),
        )
        exercise_demo(page, base, problems)
        for width in (1440, 390):
            page.set_viewport_size({"width": width, "height": 900})
            for path in ("", *(f"docs/{name}.html" for name in ORDER)):
                page.goto(f"{base}/{path}")
                hidden = count_hidden(page)
                if hidden:
                    left = page.locator(f":is({REVEALED}):not(.seen)").evaluate_all(DESCRIBE)
                    problems.append(f"/{path} à {width} px, éléments masqués : {left}")
                actual = page.evaluate("document.documentElement.scrollWidth")
                if actual > width:
                    problems.append(f"/{path} déborde : {actual} px pour {width}")
        browser.close()
        server.shutdown()
        server.server_close()
    print("\n".join(problems) or "Site, documentation et démo contrôlés, aucun problème")
    return 1 if problems else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv[1:]))
