"""Compte administrateur : mot de passe Argon2id, sessions et limitation."""

from __future__ import annotations

import hashlib
import re
import secrets
import threading
import time
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.database import Database
from app.core.errors import PanelError

SESSION_SECONDS = 12 * 3600
MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60
MIN_PASSWORD = 12
_PASSWORD_KEY = "admin_password_hash"
_NAME_KEY = "admin_name"
_NAME = re.compile(r"[\w.@-]{3,40}")


class AuthError(PanelError):
    code = "unauthenticated"
    status = 401


class CsrfError(PanelError):
    code = "csrf"
    status = 403


class TooManyAttemptsError(PanelError):
    code = "too_many_attempts"
    status = 429


@dataclass(frozen=True)
class Session:
    token: str
    csrf: str


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:
    """Seule l'empreinte des jetons de session est stockée en base."""

    def __init__(self, database: Database) -> None:
        self._db = database
        self._hasher = PasswordHasher()  # Argon2id est le type par défaut.
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS sessions ("
            "token_hash TEXT PRIMARY KEY, csrf TEXT NOT NULL, expires REAL NOT NULL)"
        )

    def is_configured(self) -> bool:
        return self._db.get_setting(_PASSWORD_KEY) is not None

    def name(self) -> str | None:
        """Nom d'administrateur, absent des comptes créés avant la version 0.2."""
        return self._db.get_setting(_NAME_KEY)

    @staticmethod
    def check_name(name: str) -> str:
        name = name.strip()
        if not _NAME.fullmatch(name):
            raise PanelError("Le nom doit contenir de 3 à 40 lettres, chiffres, points ou tirets.")
        return name

    def set_name(self, name: str) -> None:
        self._db.set_setting(_NAME_KEY, self.check_name(name))

    @staticmethod
    def check_password(password: str) -> None:
        if not MIN_PASSWORD <= len(password) <= 256:
            raise PanelError(f"Le mot de passe doit contenir au moins {MIN_PASSWORD} caractères.")

    def set_password(self, password: str) -> None:
        """Enregistre le mot de passe et ferme toutes les sessions."""
        self.check_password(password)
        self._db.set_setting(_PASSWORD_KEY, self._hasher.hash(password))
        self._db.execute("DELETE FROM sessions")

    def register_attempt(self, client: str) -> None:
        """Compte la tentative avant la vérification, donc sans course possible."""
        limit = time.monotonic() - WINDOW_SECONDS
        with self._lock:
            recent = {
                key: kept
                for key, times in self._failures.items()
                if (kept := [t for t in times if t > limit])
            }
            self._failures = recent
            attempts = recent.setdefault(client, [])
            if len(attempts) >= MAX_FAILURES:
                raise TooManyAttemptsError("Trop de tentatives. Réessayez dans 15 minutes.")
            attempts.append(time.monotonic())

    def clear_attempts(self, client: str) -> None:
        with self._lock:
            self._failures.pop(client, None)

    def _verify(self, password: str) -> bool:
        stored = self._db.get_setting(_PASSWORD_KEY)
        if stored is None:
            return False
        try:
            return self._hasher.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False

    def login(self, password: str, client: str, name: str = "") -> Session:
        self.register_attempt(client)
        expected = self.name()
        known = expected is None or secrets.compare_digest(
            name.strip().casefold().encode(), expected.casefold().encode()
        )
        # Le mot de passe est toujours vérifié : la durée ne révèle pas le nom.
        if not self._verify(password) or not known:
            self._db.log_operation(None, "login", "error", client)
            raise AuthError("Nom ou mot de passe incorrect.")
        self.clear_attempts(client)
        return self.create_session()

    def create_session(self) -> Session:
        """Ouvre une session de douze heures."""
        session = Session(secrets.token_urlsafe(32), secrets.token_urlsafe(32))
        self._db.execute("DELETE FROM sessions WHERE expires < ?", time.time())
        self._db.execute(
            "INSERT INTO sessions VALUES (?, ?, ?)",
            _digest(session.token),
            session.csrf,
            time.time() + SESSION_SECONDS,
        )
        return session

    def check(self, token: str | None) -> Session:
        """Renvoie la session correspondant au cookie, ou refuse l'accès."""
        row = token and self._db.row(
            "SELECT csrf FROM sessions WHERE token_hash = ? AND expires > ?",
            _digest(token),
            time.time(),
        )
        if not row:
            raise AuthError("Connexion requise.")
        return Session(token, row["csrf"])

    @staticmethod
    def check_csrf(session: Session, received: str | None) -> None:
        if not secrets.compare_digest(session.csrf.encode(), (received or "").encode()):
            raise CsrfError("Jeton de sécurité invalide : rechargez la page.")

    def logout(self, session: Session) -> None:
        self._db.execute("DELETE FROM sessions WHERE token_hash = ?", _digest(session.token))

    def change_password(self, current: str, new: str, client: str) -> None:
        self.register_attempt(client)
        if not self._verify(current):
            raise PanelError("Le mot de passe actuel est incorrect.")
        self.set_password(new)
        self.clear_attempts(client)
        self._db.log_operation(None, "password_changed")
