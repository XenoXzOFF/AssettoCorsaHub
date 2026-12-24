"""Base SQLite du panel : installations, processus, opérations et réglages."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS installations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    path TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS processes (
    installation_id INTEGER PRIMARY KEY REFERENCES installations(id) ON DELETE CASCADE,
    pid INTEGER,
    create_time REAL,
    stop_requested INTEGER NOT NULL DEFAULT 0,
    exit_code INTEGER,
    unexpected INTEGER NOT NULL DEFAULT 0,
    stopped_at TEXT
);
CREATE TABLE IF NOT EXISTS operations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    installation_id INTEGER REFERENCES installations(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    status TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def now() -> str:
    """Horodatage UTC au format ISO 8601."""
    return datetime.now(UTC).isoformat(timespec="seconds")


class Database:
    """Une connexion courte par opération, donc utilisable entre threads."""

    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Ouvre une transaction, validée en sortie ou annulée sur erreur."""
        connection = sqlite3.connect(self._path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def execute(self, sql: str, *params: object) -> int:
        """Exécute une écriture et renvoie l'identifiant inséré."""
        with self.connect() as connection:
            return connection.execute(sql, params).lastrowid or 0

    def rows(self, sql: str, *params: object) -> list[dict]:
        with self.connect() as connection:
            return [dict(row) for row in connection.execute(sql, params)]

    def row(self, sql: str, *params: object) -> dict | None:
        found = self.rows(sql, *params)
        return found[0] if found else None

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        found = self.row("SELECT value FROM settings WHERE key = ?", key)
        return found["value"] if found else default

    def set_setting(self, key: str, value: str) -> None:
        self.execute(
            "INSERT INTO settings VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            key,
            value,
        )

    def log_operation(
        self, installation_id: int | None, action: str, status: str = "ok", detail: str = ""
    ) -> None:
        """Ajoute une ligne à l'historique affiché dans le tableau de bord."""
        self.execute(
            "INSERT INTO operations (installation_id, action, status, detail, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            installation_id,
            action,
            status,
            detail,
            now(),
        )

    def operations(self, installation_id: int | None = None, limit: int = 50) -> list[dict]:
        if installation_id is None:
            return self.rows("SELECT * FROM operations ORDER BY id DESC LIMIT ?", limit)
        return self.rows(
            "SELECT * FROM operations WHERE installation_id = ? ORDER BY id DESC LIMIT ?",
            installation_id,
            limit,
        )
