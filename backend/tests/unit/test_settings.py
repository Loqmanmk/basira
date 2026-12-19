from pathlib import Path

import pytest
from pydantic import ValidationError

from basira.domain.detection import ObjectClass
from basira.infrastructure.settings import (
    ModelSettings,
    load_model_catalog,
    load_profile,
    load_risk_settings,
)

CONFIG_DIR = Path(__file__).parents[2] / "config"
RISK_YAML = CONFIG_DIR / "risk.yaml"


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
        ("max_closing_speed_mps: 30.0", "max_closing_speed_mps: 1.0"),
        ("side_edge_margin: 0.02", "side_edge_margin: 0.6"),
        ("side_edge_max_width: 0.5", "side_edge_max_width: 1.5"),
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


@pytest.mark.parametrize("name", ["gpu", "cpu"])
def test_each_profile_uses_a_model_from_the_catalog(name: str) -> None:
    profile = load_profile(CONFIG_DIR / f"{name}.yaml")
    catalog = load_model_catalog(CONFIG_DIR / "models.yaml")

    assert catalog.models[profile.detector.model].classes["stop sign"] is ObjectClass.STOP_SIGN
    assert profile.depth.model in catalog.depth_models


@pytest.mark.parametrize(
    "change",
    [
        {"url": "http://github.com/a/b.pt"},
        {"url": "https://example.com/a/b.pt"},
        # A branch name can point to another file tomorrow. Only a commit is fixed.
        {"url": "https://huggingface.co/a/b/resolve/main/b.pt"},
        {"file": "../b.pt"},
        {"file": "b.exe"},
        {"sha256": "abc"},
        {"size_bytes": 0},
        {"classes": {"dog": "dog"}},
        {"classes": {}},
    ],
)
def test_an_unsafe_model_entry_is_refused(change: dict[str, object]) -> None:
    entry: dict[str, object] = {
        "file": "b.pt",
        "url": "https://github.com/a/b.pt",
        "size_bytes": 10,
        "sha256": "a" * 64,
        "classes": {"person": "person"},
    }
    ModelSettings.model_validate(entry)

    with pytest.raises(ValidationError):
        ModelSettings.model_validate(entry | change)


def test_a_model_trained_here_has_no_address_but_still_a_hash() -> None:
    model = ModelSettings.model_validate(
        {"file": "street.pt", "sha256": "a" * 64, "classes": {"pole": "pole"}}
    )

    assert model.url is None


def test_a_downloaded_model_must_say_its_size() -> None:
    with pytest.raises(ValidationError):
        ModelSettings.model_validate(
            {
                "file": "b.pt",
                "url": "https://github.com/a/b.pt",
                "sha256": "a" * 64,
                "classes": {"person": "person"},
            }
        )
