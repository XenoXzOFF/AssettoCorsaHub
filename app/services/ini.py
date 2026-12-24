"""Document INI modifiable qui préserve commentaires, ordre et clés inconnues.

configparser perd les commentaires à l'écriture : ce module travaille donc
directement sur les lignes du fichier et ne touche qu'à celles qui changent.
"""

from __future__ import annotations

import re

from app.core.errors import PanelError

_SECTION = re.compile(r"^\s*\[([^\]]+)\]\s*(?:[;#].*)?$")
_COMMENT = (";", "#", "//")


class IniError(PanelError):
    """Contenu INI invalide."""

    code = "invalid_ini"
    status = 422


def _key_of(line: str) -> str | None:
    """Nom de la clé portée par une ligne, ou None."""
    stripped = line.strip()
    if not stripped or stripped.startswith(_COMMENT) or "=" not in stripped:
        return None
    return stripped.split("=", 1)[0].strip()


def _check_value(value: str) -> str:
    if "\n" in value or "\r" in value or "\x00" in value:
        raise IniError("Une valeur INI ne peut pas contenir de retour à la ligne.")
    return value.strip()


class IniDocument:
    """Sections et clés, comparées sans tenir compte de la casse."""

    def __init__(self, text: str = "") -> None:
        self._newline = "\r\n" if "\r\n" in text else "\n"
        self._lines = text.splitlines()

    def __str__(self) -> str:
        return self._newline.join(self._lines) + self._newline if self._lines else ""

    def _span(self, section: str) -> tuple[int, int] | None:
        """Indices de l'en-tête et de la fin d'une section."""
        start = None
        for index, line in enumerate(self._lines):
            if match := _SECTION.match(line):
                if start is not None:
                    return start, index
                if match[1].strip().lower() == section.lower():
                    start = index
        return None if start is None else (start, len(self._lines))

    def _find(self, section: str, key: str) -> int | None:
        span = self._span(section)
        if span is None:
            return None
        for index in range(span[0] + 1, span[1]):
            if (_key_of(self._lines[index]) or "").lower() == key.lower():
                return index
        return None

    def sections(self) -> list[str]:
        return [match[1].strip() for line in self._lines if (match := _SECTION.match(line))]

    def has_section(self, section: str) -> bool:
        return self._span(section) is not None

    def items(self, section: str) -> dict[str, str]:
        """Clés et valeurs d'une section, dans l'ordre du fichier."""
        span = self._span(section)
        result: dict[str, str] = {}
        if span:
            for line in self._lines[span[0] + 1 : span[1]]:
                if key := _key_of(line):
                    result.setdefault(key, line.split("=", 1)[1].strip())
        return result

    def get(self, section: str, key: str, default: str | None = None) -> str | None:
        index = self._find(section, key)
        return default if index is None else self._lines[index].split("=", 1)[1].strip()

    def set(self, section: str, key: str, value: str) -> None:
        """Modifie une clé, ou l'ajoute à la fin de sa section."""
        value = _check_value(value)
        if not re.fullmatch(r"[^\s=\[\];#][^=\[\]\r\n]*", key):
            raise IniError(f"Nom de clé INI invalide : {key!r}")
        index = self._find(section, key)
        if index is not None:
            if self._lines[index].split("=", 1)[1].strip() != value:
                self._lines[index] = f"{self._lines[index].split('=', 1)[0]}={value}"
            return
        self.add_section(section)
        start, end = self._span(section)
        # Les lignes vides qui séparent deux sections restent à leur place.
        while end > start + 1 and not self._lines[end - 1].strip():
            end -= 1
        self._lines.insert(end, f"{key}={value}")

    def remove_key(self, section: str, key: str) -> None:
        index = self._find(section, key)
        if index is not None:
            del self._lines[index]

    def add_section(self, section: str) -> None:
        if self.has_section(section):
            return
        if not re.fullmatch(r"[^\[\]\r\n]+", section):
            raise IniError(f"Nom de section INI invalide : {section!r}")
        if self._lines and self._lines[-1].strip():
            self._lines.append("")
        self._lines.append(f"[{section}]")

    def remove_section(self, section: str) -> None:
        if span := self._span(section):
            del self._lines[span[0] : span[1]]

    def rename_section(self, old: str, new: str) -> None:
        if span := self._span(old):
            self._lines[span[0]] = f"[{new}]"


def validate_ini(text: str) -> None:
    """Refuse un fichier mal formé en indiquant la ligne en cause."""
    seen: set[str] = set()
    current = False
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith(_COMMENT):
            continue
        if match := _SECTION.match(line):
            name = match[1].strip().lower()
            if name in seen:
                raise IniError(f"Ligne {number} : la section [{match[1]}] existe déjà.")
            seen.add(name)
            current = True
        elif _key_of(line) in (None, ""):
            raise IniError(f"Ligne {number} : « clé=valeur » ou « [SECTION] » attendu.")
        elif not current:
            raise IniError(f"Ligne {number} : clé placée avant toute section.")
