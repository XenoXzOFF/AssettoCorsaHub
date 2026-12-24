"""Éditeurs YAML et INI, trafic IA et sauvegardes."""

import pytest

from app.core.errors import ConflictError, PanelError
from app.services import traffic
from app.services.backups import ROTATION, BackupManager
from app.services.config_files import ConfigFiles
from app.services.installations import NotFoundError
from app.services.server_config import ensure_infinite_practice, read_form, update_form
from app.services.yaml_config import YamlError, list_options, update_options, validate_yaml

EXTRA = """# Enable AI traffic
EnableAi: false
MaxPing: 500 # en ms
LoadingImageUrl:
EnablePlugins: []
AiParams:
                # Densité
                TrafficDensity: 1
                NamePrefix: Traffic
CleInconnue: "a: b"
---
!RandomWeatherConfiguration
MinWeatherDurationMinutes: 5
"""

ENTRIES = """[CAR_0]
MODEL=abarth500
SKIN=rouge
; note
[CAR_1]
MODEL=bmw_m3
AI=fixed
PERSO=1

[CAR_2]
MODEL=supra
"""


def test_yaml_options_are_described():
    options = {option["path"]: option for option in list_options(EXTRA)}
    assert options["EnableAi"]["value"] is False
    assert options["EnableAi"]["description"] == "Enable AI traffic"
    assert options["AiParams.TrafficDensity"]["type"] == "number"
    assert "EnablePlugins" not in options


def test_yaml_update_touches_only_values():
    changes = {
        "EnableAi": True,
        "LoadingImageUrl": "https://exemple.org/a.png",
        "AiParams.TrafficDensity": "0,5",
        "AiParams.NamePrefix": "true",
    }
    expected = (
        EXTRA.replace("EnableAi: false", "EnableAi: true")
        .replace("LoadingImageUrl:", 'LoadingImageUrl: "https://exemple.org/a.png"')
        .replace("TrafficDensity: 1", "TrafficDensity: 0.5")
        .replace("NamePrefix: Traffic", 'NamePrefix: "true"')
    )
    assert update_options(EXTRA, changes) == expected


@pytest.mark.parametrize(
    "changes", [{"Absente": 1}, {"EnableAi": "oui"}, {"MaxPing": "abc"}, {"MaxPing": "nan"}]
)
def test_yaml_rejects_bad_changes(changes):
    with pytest.raises(YamlError):
        update_options(EXTRA, changes)


def test_yaml_errors_have_line_numbers():
    with pytest.raises(YamlError) as broken:
        validate_yaml("A: 1\nB: [1, 2\nC: 3\n")
    assert broken.value.line
    with pytest.raises(YamlError, match="Ligne 2"):
        validate_yaml("A: 1\nA: 2\n")


def test_traffic_bulk_edit_and_unknown_keys():
    text = traffic.update_cars(ENTRIES, ["CAR_0", "CAR_2"], {"AI": "auto"})
    assert [car["ai"] for car in traffic.list_cars(text)] == ["auto", "fixed", "auto"]
    assert "PERSO=1" in text and "; note" in text
    with pytest.raises(PanelError):
        traffic.update_cars(ENTRIES, ["CAR_0"], {"AI": "turbo"})


def test_traffic_remove_and_add_keep_consecutive_numbers():
    text = traffic.remove_cars(ENTRIES, ["CAR_0"])
    text = traffic.add_cars(text, {"MODEL": "miata"}, count=2)
    cars = traffic.list_cars(text)
    assert [car["id"] for car in cars] == ["CAR_0", "CAR_1", "CAR_2", "CAR_3"]
    assert [car["values"]["MODEL"] for car in cars] == ["bmw_m3", "supra", "miata", "miata"]


def test_traffic_disable_then_enable():
    text = traffic.set_enabled(ENTRIES, ["CAR_1"], False)
    disabled = [car for car in traffic.list_cars(text) if not car["enabled"]]
    assert [car["values"]["MODEL"] for car in disabled] == ["bmw_m3"]
    assert "[CAR_1]\nMODEL=supra" in text
    restored = traffic.set_enabled(text, [disabled[0]["id"]], True)
    assert all(car["enabled"] for car in traffic.list_cars(restored))
    with pytest.raises(PanelError, match="au moins une"):
        traffic.remove_cars(ENTRIES, ["CAR_0", "CAR_1", "CAR_2"])


def test_server_form():
    text = "[SERVER]\nNAME=A\nX=1\n\n[PRACTICE]\nTIME=5\n"
    assert read_form(text)["infinite_practice"] is False
    fixed = ensure_infinite_practice(text)
    assert fixed == "[SERVER]\nNAME=A\nX=1\n\n[PRACTICE]\nTIME=5\nINFINITE=1\n"
    updated = update_form(fixed, {"SERVER.NAME": "B", "RACE.LAPS": ""})
    assert "NAME=B\nX=1" in updated and "[RACE]" not in updated
    with pytest.raises(PanelError):
        update_form(text, {"SERVER.UDP_PORT": 70000})
    with pytest.raises(PanelError):
        update_form(text, {"SERVER.ADMIN_PASSWORD": "court"})


@pytest.fixture
def root(tmp_path):
    folder = tmp_path / "serveur"
    (folder / "cfg").mkdir(parents=True)
    (folder / "logs").mkdir()
    (folder / "cfg/entry_list.ini").write_text(ENTRIES)
    (folder / "admins.txt").write_text("1")
    (folder / "AssettoServer.exe").write_text("binaire")
    (folder / "logs/log.txt").write_text("x")
    return folder


def test_backup_and_restore(root, tmp_path):
    manager = BackupManager(tmp_path / "backups")
    backup = manager.create(1, root)
    assert backup["files"] == ["admins.txt", "cfg/entry_list.ini"]
    (root / "cfg/entry_list.ini").write_text("cassé")
    assert manager.restore(1, backup["id"], root) == 2
    assert (root / "cfg/entry_list.ini").read_text() == ENTRIES
    assert {entry["kind"] for entry in manager.list(1)} == {"manual", "pre_restore"}
    assert not list(root.glob(".asm-*"))
    full = manager.create(1, root, scope="full")
    assert "AssettoServer.exe" in full["files"] and "logs/log.txt" not in full["files"]


def test_backup_ids_and_rotation(root, tmp_path):
    manager = BackupManager(tmp_path / "backups")
    with pytest.raises(NotFoundError):
        manager.delete(1, "../../panel")
    for _ in range(ROTATION["auto"] + 2):
        manager.create(1, root, "auto")
    assert len(manager.list(1)) == ROTATION["auto"]


def test_config_edit_is_backed_up_and_validated(root, tmp_path):
    manager = BackupManager(tmp_path / "backups")
    configs = ConfigFiles(manager)
    _, revision = configs.read(root, "entry_list.ini")
    with pytest.raises(PanelError):
        configs.edit(1, root, "entry_list.ini", revision, lambda _text: "n'importe quoi")
    assert manager.list(1) == []
    configs.edit(1, root, "entry_list.ini", revision, lambda text: text + "\n; fin\n")
    assert [entry["kind"] for entry in manager.list(1)] == ["pre_edit"]
    with pytest.raises(ConflictError):
        configs.edit(1, root, "entry_list.ini", revision, lambda text: text)
    with pytest.raises(NotFoundError, match="premier"):
        configs.read(root, "extra_cfg.yml")
