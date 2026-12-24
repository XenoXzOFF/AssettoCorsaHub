"""Premier lancement : création du compte administrateur depuis le navigateur.

Un code à usage unique, visible seulement par la personne qui a installé le
panel, empêche un inconnu de créer le compte à sa place.
"""

from __future__ import annotations

import os
import re
import secrets
from pathlib import Path

from app.core.errors import ConflictError, PanelError
from app.services.auth import AuthError, AuthService, Session

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_NAME = re.compile(r"[\w.@-]{3,40}")


def _normalize(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", code.upper())


class SetupService:
    """Le code disparaît dès que le compte existe."""

    def __init__(self, auth: AuthService, path: Path) -> None:
        self._auth = auth
        self._path = path

    def code(self) -> str | None:
        """Code d'installation, créé au besoin ; None si le compte existe."""
        if self._auth.is_configured():
            self._path.unlink(missing_ok=True)
            return None
        if self._path.is_file():
            saved = self._path.read_text("utf-8").strip()
            if len(_normalize(saved)) == 12:
                return saved
            self._path.unlink()
        code = "-".join("".join(secrets.choice(_ALPHABET) for _ in range(4)) for _ in range(3))
        self._path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(self._path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(code + "\n")
        return code

    def check(self, code: str, client: str) -> None:
        """Vérifie le code, avec la même limite de tentatives que la connexion."""
        expected = self.code()
        if expected is None:
            raise ConflictError("Le compte administrateur existe déjà.")
        self._auth.register_attempt(client)
        if not secrets.compare_digest(_normalize(code), _normalize(expected)):
            raise AuthError("Code d'installation incorrect.")
        self._auth.clear_attempts(client)

    def complete(self, code: str, name: str, password: str, client: str) -> Session:
        """Crée le compte puis ouvre la première session."""
        self.check(code, client)
        name = name.strip()
        if not _NAME.fullmatch(name):
            raise PanelError("Le nom doit contenir de 3 à 40 lettres, chiffres, points ou tirets.")
        self._auth.set_password(password)
        self._auth.set_name(name)
        self._path.unlink(missing_ok=True)
        return self._auth.create_session()
