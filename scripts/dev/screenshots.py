"""Contrôle l'interface dans un vrai navigateur et produit les captures.

Le panel est lancé en mode simulation dans un dossier temporaire. Le script
échoue si une page affiche une erreur ou déborde en largeur sur mobile.

Prérequis : pip install playwright, et Microsoft Edge ou Google Chrome.
Utilisation : python scripts/dev/screenshots.py [msedge|chrome]
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import uvicorn  # noqa: E402
from playwright.sync_api import Page, sync_playwright  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

PORT = 8499
PASSWORD = "captures-en-simulation"
OUTPUT = ROOT / "assets" / "screenshots"
PAGES = {
    "dashboard": "dashboard",
    "installations": None,
    "install": "assistant-installation",
    "server": None,
    "logs": "logs",
    "traffic": "trafic-ia",
    "config": "editeur-configuration",
    "content": None,
    "backups": "sauvegardes",
    "settings": "parametres",
    "security": None,
}


def open_page(page: Page, name: str) -> None:
    """Navigue vers une page et attend son contenu."""
    page.evaluate("name => { location.hash = '#/' + name; }", name)
    page.wait_for_selector(f'.nav a[href="#/{name}"][aria-current]', state="attached")
    page.wait_for_selector(".page h1")
    page.wait_for_timeout(700)


def exercise(page: Page) -> None:
    """Essaie les actions principales comme le ferait un utilisateur."""
    open_page(page, "dashboard")
    page.get_by_role("button", name="Démarrer", exact=True).click()
    page.wait_for_selector(".flag.running")
    page.get_by_role("button", name="Sauvegarder", exact=True).click()
    page.get_by_text("Sauvegarde créée").wait_for()

    open_page(page, "server")
    page.get_by_role("button", name="Diagnostiquer").click()
    page.locator(".diagnostic li").first.wait_for()

    open_page(page, "traffic")
    page.get_by_role("button", name="Ajouter une voiture").click()
    dialog = page.locator("dialog")
    dialog.get_by_label("Modèle").fill("simulation_camion")
    dialog.get_by_label("Pilote").fill("Trafic")
    dialog.get_by_label("Mode IA").select_option("fixed")
    dialog.get_by_label("Nombre d'exemplaires").fill("4")
    dialog.get_by_role("button", name="Enregistrer").click()
    dialog.wait_for(state="detached")
    page.get_by_text("CAR_5").wait_for()

    open_page(page, "config")
    page.get_by_role("tab", name="extra_cfg.yml").click()
    page.wait_for_selector(".editor textarea")
    page.locator(".editor textarea").fill("A: 1\nA: 2\n")
    page.get_by_role("button", name="Valider et enregistrer").click()
    page.get_by_text("Ligne 2").wait_for()


def first_launch(page: Page) -> None:
    """Crée le compte dans le navigateur, puis se déconnecte et se reconnecte."""
    page.get_by_role("button", name="Continuer").click()
    page.get_by_text("Votre machine").wait_for()
    page.get_by_role("button", name="Continuer").click()
    page.get_by_label("Nom").fill("admin")
    field = page.get_by_label("Mot de passe", exact=True)
    field.fill(PASSWORD)
    page.get_by_role("button", name="Afficher le mot de passe").first.click()
    assert field.get_attribute("type") == "text"
    page.screenshot(path=OUTPUT / "premier-lancement.png")
    page.get_by_label("Confirmation").fill(PASSWORD)
    page.get_by_role("button", name="Créer le compte").click()
    page.wait_for_selector(".page h1")
    assert "setup" not in page.url
    page.get_by_role("button", name="Se déconnecter").click()
    page.get_by_role("button", name="Se connecter").wait_for()
    page.get_by_label("Nom").fill("admin")
    page.get_by_label("Mot de passe administrateur").fill(PASSWORD)
    page.get_by_role("button", name="Se connecter").click()
    page.wait_for_selector(".page h1")


def main(argv: list[str]) -> int:
    channel = argv[0] if argv else "msedge"
    # Dossier public sous Windows : le nom de session n'apparaît pas à l'image.
    data_dir = Path(tempfile.mkdtemp(prefix="asm-", dir=os.environ.get("PUBLIC")))
    app = create_app(Settings(data_dir=data_dir, port=PORT, simulation=True))
    panel = app.state.panel
    code = panel.setup.code()
    server = uvicorn.Server(
        uvicorn.Config(app, port=PORT, log_level="warning", timeout_graceful_shutdown=2)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started and thread.is_alive():
        time.sleep(0.1)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    problems: list[str] = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel=channel)
            size = {"width": 1440, "height": 900}
            # Sans animation, chaque capture montre l'état final.
            page = browser.new_page(viewport=size, locale="fr-FR", reduced_motion="reduce")
            page.set_default_timeout(15_000)
            page.on("pageerror", lambda error: problems.append(f"exception : {error}"))
            page.goto(f"http://127.0.0.1:{PORT}/#/setup/{code}")
            first_launch(page)
            # Avant ce point, un refus de connexion serait normal.
            page.on(
                "console",
                lambda message: (
                    message.type == "error"
                    and "422" not in message.text
                    and problems.append(f"console : {message.text}")
                ),
            )
            exercise(page)
            page.wait_for_timeout(4500)
            for name, capture in PAGES.items():
                open_page(page, name)
                for notice in page.locator(".notice.bad:visible").all_inner_texts():
                    problems.append(f"{name} : {notice}")
                if capture:
                    page.screenshot(path=OUTPUT / f"{capture}.png")
            page.set_viewport_size({"width": 390, "height": 844})
            for name in PAGES:
                open_page(page, name)
                width = page.evaluate("document.documentElement.scrollWidth")
                if width > 390:
                    problems.append(f"{name} : déborde sur mobile ({width} px)")
            browser.close()
    finally:
        for item in panel.installations.list():
            if panel.processes.is_running(item["id"], Path(item["path"])):
                panel.stop_server(item["id"])
        server.should_exit = True
        thread.join(10)
        shutil.rmtree(data_dir, ignore_errors=True)
    print("\n".join(problems) or f"{len(PAGES)} pages contrôlées, aucun problème")
    return 1 if problems else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv[1:]))
