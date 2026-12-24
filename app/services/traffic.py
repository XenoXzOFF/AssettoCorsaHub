"""Édition de entry_list.ini : voitures des joueurs et trafic IA.

AssettoServer ignore toutes les voitures situées après un numéro manquant.
Les sections sont donc renumérotées après chaque ajout ou suppression. Une
voiture désactivée est gardée dans une section [DISABLED_CAR_n], que le
serveur ne lit pas.
"""

from __future__ import annotations

import re

from app.core.errors import PanelError
from app.services.ini import IniDocument, IniError, validate_ini

AI_MODES = ("none", "auto", "fixed")
MAX_CARS = 255
_CAR = re.compile(r"^(DISABLED_)?CAR_(\d+)$", re.IGNORECASE)
_KEY = re.compile(r"[A-Z][A-Z0-9_]*")


def _car_sections(document: IniDocument) -> list[str]:
    return [name for name in document.sections() if _CAR.match(name)]


def list_cars(text: str) -> list[dict]:
    """Voitures du fichier, avec toutes leurs clés."""
    document = IniDocument(text)
    cars = []
    for section in _car_sections(document):
        values = {key.upper(): value for key, value in document.items(section).items()}
        ai = values.get("AI", "none").lower()
        cars.append(
            {
                "id": section,
                "enabled": not section.upper().startswith("DISABLED_"),
                "ai": ai if ai in AI_MODES else "none",
                "values": values,
            }
        )
    return cars


def _renumber(document: IniDocument) -> None:
    """Rend les numéros consécutifs, en passant par des noms temporaires."""
    sections = _car_sections(document)
    for index, name in enumerate(sections):
        prefix = "D" if name.upper().startswith("DISABLED_") else "E"
        document.rename_section(name, f"__{prefix}_{index}")
    counters = {"D": 0, "E": 0}
    for name in document.sections():
        if match := re.fullmatch(r"__([DE])_\d+", name):
            kind = match[1]
            label = "DISABLED_CAR" if kind == "D" else "CAR"
            document.rename_section(name, f"{label}_{counters[kind]}")
            counters[kind] += 1


def _apply_values(document: IniDocument, section: str, values: dict[str, str]) -> None:
    for raw_key, raw_value in values.items():
        key, value = raw_key.upper(), str(raw_value).strip()
        if not _KEY.fullmatch(key):
            raise IniError(f"Nom de clé invalide : {raw_key!r}")
        if key == "AI":
            value = value.lower()
            if value not in AI_MODES:
                raise PanelError("Le mode IA doit être none, auto ou fixed.")
        if key == "MODEL" and not re.fullmatch(r"[^\\/:*?\"<>|]+", value):
            raise PanelError("Le modèle de voiture est vide ou invalide.")
        document.set(section, key, value)


def _load(text: str, ids: list[str]) -> IniDocument:
    validate_ini(text)
    document = IniDocument(text)
    known = set(_car_sections(document))
    if missing := [car for car in ids if car not in known]:
        raise PanelError(f"Voiture introuvable : {missing[0]}")
    return document


def update_cars(text: str, ids: list[str], values: dict[str, str]) -> str:
    """Modifie une ou plusieurs voitures à la fois."""
    document = _load(text, ids)
    for section in ids:
        _apply_values(document, section, values)
    return str(document)


def add_cars(text: str, values: dict[str, str], count: int = 1) -> str:
    """Ajoute une ou plusieurs voitures identiques."""
    document = _load(text, [])
    if not values.get("MODEL"):
        raise PanelError("Le modèle de voiture est obligatoire.")
    if count < 1 or len(_car_sections(document)) + count > MAX_CARS:
        raise PanelError(f"La liste est limitée à {MAX_CARS} voitures.")
    _renumber(document)
    active = sum(car["enabled"] for car in list_cars(str(document)))
    for index in range(active, active + count):
        document.add_section(f"CAR_{index}")
        _apply_values(document, f"CAR_{index}", values)
    return str(document)


def _require_active(document: IniDocument) -> str:
    text = str(document)
    if not any(car["enabled"] for car in list_cars(text)):
        raise PanelError("AssettoServer exige au moins une voiture active.")
    return text


def remove_cars(text: str, ids: list[str]) -> str:
    """Supprime des voitures puis renumérote les suivantes."""
    document = _load(text, ids)
    for section in ids:
        document.remove_section(section)
    _renumber(document)
    return _require_active(document)


def set_enabled(text: str, ids: list[str], enabled: bool) -> str:
    """Active ou désactive des voitures sans perdre leurs réglages."""
    document = _load(text, ids)
    for index, section in enumerate(ids):
        if section.upper().startswith("DISABLED_") == enabled:
            # Numéro provisoire hors plage, corrigé par la renumérotation.
            label = "CAR" if enabled else "DISABLED_CAR"
            document.rename_section(section, f"{label}_{10_000 + index}")
    _renumber(document)
    return _require_active(document)
