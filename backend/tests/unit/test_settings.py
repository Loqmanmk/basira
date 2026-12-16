from pathlib import Path

import pytest
from pydantic import ValidationError

from basira.infrastructure.settings import load_risk_settings

RISK_YAML = Path(__file__).parents[2] / "config" / "risk.yaml"


def write_changed(tmp_path: Path, old: str, new: str) -> Path:
    text = RISK_YAML.read_text(encoding="utf-8")
    assert text.count(old) == 1, "the test must change exactly one place"
    path = tmp_path / "risk.yaml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    return path


def test_the_project_config_is_valid() -> None:
    settings = load_risk_settings(RISK_YAML)

    assert settings.approaching_vehicle.time_to_contact_s.enter == 3.0
    assert settings.announcement.max_age_ms == 700


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("cooldown_ms: 5000", "cooldown_ms: -1"),
        ("cooldown_ms: 5000", "cooldown: 5000"),
        ("min_sightings: 3", "min_sightings: 0"),
        ("min_closing_speed_mps: 2.0", "min_closing_speed_mps: .nan"),
        ("left: 0.33", "left: 0.9"),
        ("{ enter: 3.0, exit: 4.0 }", "{ enter: 4.0, exit: 3.0 }"),
        ("{ enter: 3.0, exit: 4.0 }", "{ enter: 3.0, exit: .inf }"),
    ],
)
def test_a_wrong_value_is_refused_when_loading(tmp_path: Path, old: str, new: str) -> None:
    with pytest.raises(ValidationError):
        load_risk_settings(write_changed(tmp_path, old, new))


def test_an_empty_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "risk.yaml"
    path.write_text("", encoding="utf-8")

    with pytest.raises(ValidationError):
        load_risk_settings(path)
