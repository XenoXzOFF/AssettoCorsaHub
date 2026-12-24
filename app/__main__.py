"""Ligne de commande : python -m app [run | set-password]."""

from __future__ import annotations

import argparse
import getpass
import sys

import uvicorn

from app.core.config import load_settings
from app.core.database import Database
from app.core.errors import PanelError
from app.main import create_app
from app.services.auth import AuthService


def set_password() -> int:
    """Crée ou remplace le mot de passe administrateur."""
    password = getpass.getpass("Nouveau mot de passe (12 caractères minimum) : ")
    if password != getpass.getpass("Confirmez le mot de passe : "):
        print("Les deux saisies sont différentes.")
        return 1
    try:
        AuthService(Database(load_settings().data_dir / "panel.db")).set_password(password)
    except PanelError as exc:
        print(exc.message)
        return 1
    print("Mot de passe enregistré.")
    return 0


def run() -> int:
    settings = load_settings()
    application = create_app(settings)
    if application.state.panel.system.is_admin:
        print("Attention : ne lancez pas le panel en administrateur.")
    if settings.host not in ("127.0.0.1", "localhost", "::1") and not settings.cookie_secure:
        print("Attention : accès distant sans HTTPS. Utilisez un proxy HTTPS ou un VPN.")
    print(f"AssettoServer Manager : http://{settings.host}:{settings.port}")
    uvicorn.run(
        application,
        host=settings.host,
        port=settings.port,
        log_level="warning",
        server_header=False,
        # Permet l'arrêt du panel même si un navigateur garde un flux ouvert.
        timeout_graceful_shutdown=5,
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app", description=__doc__)
    parser.add_argument("command", nargs="?", default="run", choices=("run", "set-password"))
    return set_password() if parser.parse_args().command == "set-password" else run()


if __name__ == "__main__":
    sys.exit(main())
