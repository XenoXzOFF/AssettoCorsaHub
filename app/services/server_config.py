"""Formulaire simplifié de server_cfg.ini."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from app.core.errors import PanelError
from app.services.ini import IniDocument, validate_ini


@dataclass(frozen=True)
class Field:
    section: str
    key: str
    label: str
    group: str
    type: str = "text"
    minimum: float | None = None
    maximum: float | None = None
    help: str = ""

    @property
    def id(self) -> str:
        return f"{self.section}.{self.key}"


def _session(section: str, label: str) -> list[Field]:
    return [
        Field(section, "NAME", "Nom de la session", label),
        Field(section, "TIME", "Durée (minutes)", label, "number", 0, 100_000),
        Field(section, "IS_OPEN", "Accès à la session", label, "number", 0, 2),
    ]


FIELDS = [
    Field("SERVER", "NAME", "Nom du serveur", "Général"),
    Field("SERVER", "PASSWORD", "Mot de passe", "Général", "password", help="Vide : public."),
    Field(
        "SERVER",
        "ADMIN_PASSWORD",
        "Mot de passe administrateur",
        "Général",
        "password",
        help="Obligatoire, 8 caractères au minimum.",
    ),
    Field("SERVER", "MAX_CLIENTS", "Nombre maximum de joueurs", "Général", "number", 1, 255),
    Field("SERVER", "REGISTER_TO_LOBBY", "Publier dans le lobby", "Général", "bool"),
    Field("SERVER", "TRACK", "Circuit", "Circuit", help="Nom du dossier du circuit."),
    Field("SERVER", "CONFIG_TRACK", "Configuration de piste", "Circuit"),
    Field("SERVER", "UDP_PORT", "Port UDP", "Réseau", "number", 1, 65535),
    Field("SERVER", "TCP_PORT", "Port TCP", "Réseau", "number", 1, 65535),
    Field("SERVER", "HTTP_PORT", "Port HTTP", "Réseau", "number", 1, 65535),
    Field("SERVER", "SUN_ANGLE", "Angle du soleil", "Météo", "number", -180, 180),
    Field("SERVER", "TIME_OF_DAY_MULT", "Vitesse du temps", "Météo", "number", 0, 1000),
    Field("WEATHER_0", "GRAPHICS", "Type de météo", "Météo"),
    Field("WEATHER_0", "BASE_TEMPERATURE_AMBIENT", "Température air", "Météo", "number", -50, 80),
    Field(
        "WEATHER_0",
        "BASE_TEMPERATURE_ROAD",
        "Écart de température piste",
        "Météo",
        "number",
        -50,
        80,
    ),
    *_session("PRACTICE", "Pratique"),
    Field("PRACTICE", "INFINITE", "Pratique infinie", "Pratique", "bool"),
    *_session("QUALIFY", "Qualification"),
    *_session("RACE", "Course"),
    Field("RACE", "LAPS", "Nombre de tours", "Course", "number", 0, 1000),
    Field("RACE", "WAIT_TIME", "Attente avant départ (s)", "Course", "number", 0, 3600),
]
_BY_ID = {field.id: field for field in FIELDS}


def read_form(text: str) -> dict:
    """Valeurs actuelles et avertissements."""
    document = IniDocument(text)
    fields = [
        {**asdict(field), "id": field.id, "value": document.get(field.section, field.key)}
        for field in FIELDS
    ]
    warnings = []
    infinite = document.get("PRACTICE", "INFINITE") == "1"
    if not infinite:
        warnings.append("INFINITE=1 est absent de la section [PRACTICE].")
    if len(document.get("SERVER", "ADMIN_PASSWORD") or "") < 8:
        warnings.append("Le mot de passe administrateur est vide ou trop court.")
    return {"fields": fields, "infinite_practice": infinite, "warnings": warnings}


def _check(field: Field, value: object) -> str:
    if field.type == "bool":
        if value in (True, "1", 1):
            return "1"
        if value in (False, "0", 0):
            return "0"
        raise PanelError(f"{field.label} attend oui ou non.")
    text = str(value).strip()
    if field.type == "number":
        try:
            number = float(text)
        except ValueError as exc:
            raise PanelError(f"{field.label} attend un nombre.") from exc
        if not field.minimum <= number <= field.maximum:
            raise PanelError(
                f"{field.label} doit être compris entre {field.minimum} et {field.maximum}."
            )
    if field.id == "SERVER.ADMIN_PASSWORD" and len(text) < 8:
        raise PanelError("Le mot de passe administrateur doit contenir 8 caractères ou plus.")
    if field.id in ("SERVER.NAME", "SERVER.TRACK") and not text:
        raise PanelError(f"{field.label} est obligatoire.")
    return text


def update_form(text: str, changes: dict[str, object]) -> str:
    """Applique les champs modifiés et laisse tout le reste intact.

    Une valeur nulle ou vide pour une clé absente est ignorée : créer une
    section de session suffirait à activer cette session.
    """
    validate_ini(text)
    document = IniDocument(text)
    for identifier, value in changes.items():
        field = _BY_ID.get(identifier)
        if field is None:
            raise PanelError(f"Champ inconnu : {identifier}")
        if value in (None, "") and document.get(field.section, field.key) is None:
            continue
        if value in (None, "") and field.type == "number":
            document.remove_key(field.section, field.key)
            continue
        document.set(field.section, field.key, _check(field, value))
    return str(document)


def ensure_infinite_practice(text: str) -> str:
    """Ajoute INFINITE=1 dans [PRACTICE], sans toucher aux autres sections."""
    validate_ini(text)
    document = IniDocument(text)
    document.set("PRACTICE", "INFINITE", "1")
    return str(document)
