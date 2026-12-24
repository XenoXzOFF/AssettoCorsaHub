"""Le document INI ne modifie que ce qui est demandé."""

import pytest

from app.services.ini import IniDocument, IniError, validate_ini

SAMPLE = """; en-tête
[SERVER]
NAME=Mon serveur ; ouvert
CLE_INCONNUE = 42

[PRACTICE]
; commentaire conservé
TIME=10

[WEATHER_0]
GRAPHICS=3_clear_type=15
"""


def test_untouched_document_is_identical():
    assert str(IniDocument(SAMPLE)) == SAMPLE
    windows = SAMPLE.replace("\n", "\r\n")
    assert str(IniDocument(windows)) == windows


def test_values_keep_equal_signs_and_semicolons():
    document = IniDocument(SAMPLE)
    assert document.get("WEATHER_0", "GRAPHICS") == "3_clear_type=15"
    assert document.get("server", "name") == "Mon serveur ; ouvert"
    assert document.get("SERVER", "ABSENTE") is None


def test_set_adds_key_only_in_its_section():
    document = IniDocument(SAMPLE)
    document.set("PRACTICE", "INFINITE", "1")
    assert str(document) == SAMPLE.replace("TIME=10\n", "TIME=10\nINFINITE=1\n")


def test_remove_and_rename_section():
    document = IniDocument(SAMPLE)
    document.remove_section("PRACTICE")
    document.rename_section("WEATHER_0", "WEATHER_1")
    assert document.sections() == ["SERVER", "WEATHER_1"]


def test_line_injection_is_rejected():
    with pytest.raises(IniError):
        IniDocument(SAMPLE).set("SERVER", "NAME", "x\nADMIN_PASSWORD=pirate")


@pytest.mark.parametrize(
    ("text", "line"),
    [("[A]\nligne cassée\n", 2), ("CLE=1\n", 1), ("[A]\nX=1\n[a]\n", 3)],
)
def test_validation_reports_line(text, line):
    with pytest.raises(IniError, match=f"Ligne {line}"):
        validate_ini(text)


def test_validation_accepts_sample():
    validate_ini(SAMPLE)
