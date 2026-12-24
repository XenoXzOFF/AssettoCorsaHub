"""Ligne de commande : python -m app [run | setup-code | set-password]."""

from __future__ import annotations

import argparse
import getpass
import sys
from typing import TYPE_CHECKING

# Les autres modules sont importés à l'usage : le superviseur doit pouvoir
# remplacer les bibliothèques, ce que Windows interdit si elles sont chargées.
from app.updater import RESTART_CODE, supervise

if TYPE_CHECKING:
    from app.core.config import Settings


def set_password(if_missing: bool = False) -> int:
    """Crée ou remplace le mot de passe administrateur."""
    from app.core.config import load_settings
    from app.core.database import Database
    from app.core.errors import PanelError
    from app.services.auth import AuthService

    auth = AuthService(Database(load_settings().data_dir / "panel.db"))
    if if_missing and auth.is_configured():
        print("Le mot de passe est déjà configuré.")
        return 0
    if name := auth.name():
        print(f"Nom d'administrateur : {name}")
    password = getpass.getpass("Nouveau mot de passe (12 caractères minimum) : ")
    if password != getpass.getpass("Confirmez le mot de passe : "):
        print("Les deux saisies sont différentes.")
        return 1
    try:
        auth.set_password(password)
    except PanelError as exc:
        print(exc.message)
        return 1
    print("Mot de passe enregistré.")
    return 0


def _print_setup(code: str, settings: Settings) -> None:
    """Adresse de la page d'installation, code compris."""
    if settings.host in ("0.0.0.0", "::"):
        hosts = [h for h in settings.allowed_hosts if h not in ("127.0.0.1", "localhost", "::1")]
        host = next((h for h in hosts if "*" not in h), "127.0.0.1")
    else:
        host = settings.host
    print("Aucun compte administrateur : terminez l'installation dans votre navigateur.")
    print(f"  Adresse : http://{host}:{settings.port}/#/setup/{code}")
    print(f"  Code    : {code}", flush=True)


def setup_code() -> int:
    """Affiche le code demandé par la page de premier lancement."""
    from app.core.config import load_settings
    from app.core.database import Database
    from app.services.auth import AuthService
    from app.services.setup import SetupService

    settings = load_settings()
    auth = AuthService(Database(settings.data_dir / "panel.db"))
    code = SetupService(auth, settings.data_dir / "setup-code.txt").code()
    if code is None:
        print("Le compte administrateur existe déjà.")
    else:
        _print_setup(code, settings)
    return 0


def run() -> int:
    import uvicorn

    from app.core.config import load_settings
    from app.main import create_app

    settings = load_settings()
    application = create_app(settings)
    panel = application.state.panel
    if panel.system.is_admin:
        print("Attention : ne lancez pas le panel en administrateur.")
    if settings.host not in ("127.0.0.1", "localhost", "::1") and not settings.cookie_secure:
        print("Attention : accès distant sans HTTPS. Utilisez un proxy HTTPS ou un VPN.")
    print(f"AssettoServer Manager : http://{settings.host}:{settings.port}", flush=True)
    if code := panel.setup.code():
        _print_setup(code, settings)
    server = uvicorn.Server(
        uvicorn.Config(
            application,
            host=settings.host,
            port=settings.port,
            log_level="warning",
            server_header=False,
            # Permet l'arrêt du panel même si un navigateur garde un flux ouvert.
            timeout_graceful_shutdown=3,
        )
    )
    restarting = False

    def restart() -> None:
        nonlocal restarting
        restarting = True
        server.should_exit = True

    panel.updates.request_restart = restart
    server.run()
    if restarting:
        return RESTART_CODE
    return 0 if server.started else 1


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app", description=__doc__)
    commands = ("run", "setup-code", "set-password")
    parser.add_argument("command", nargs="?", default="run", choices=commands)
    parser.add_argument(
        "--if-missing", action="store_true", help="ne rien changer si un mot de passe existe"
    )
    parser.add_argument(
        "--supervise", action="store_true", help="permettre les mises à jour depuis le panel"
    )
    arguments = parser.parse_args()
    if arguments.command == "set-password":
        return set_password(arguments.if_missing)
    if arguments.command == "setup-code":
        return setup_code()
    return supervise() if arguments.supervise else run()


if __name__ == "__main__":
    sys.exit(main())
