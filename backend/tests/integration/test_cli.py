import logging
from pathlib import Path

import pytest
from builders import detected, write_video
from fakes import FakeDepthEstimator, FakeDetector

from basira import cli
from basira.domain.detection import ObjectClass


@pytest.fixture(autouse=True)
def fake_models(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "build_detector", lambda *_: FakeDetector([detected(ObjectClass.CAR)]))
    monkeypatch.setattr(cli, "build_depth_estimator", lambda *_: FakeDepthEstimator())


def test_analyze_creates_the_result_and_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The videos are private, so no copy may be left anywhere."""
    monkeypatch.chdir(tmp_path)
    write_video(tmp_path / "in.mp4")

    with caplog.at_level(logging.INFO):
        code = cli.main(["analyze", "in.mp4", "--output", "out.mp4"])

    assert code == 0
    assert sorted(path.name for path in tmp_path.iterdir()) == ["in.mp4", "out.mp4"]
    # 5 images at 10 per second, the speed of the live app: all are kept.
    assert "images=5" in caplog.text
    assert "different objects: car=1" in caplog.text


def test_a_mistake_gives_a_clear_message_and_an_error_code(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    code = cli.main(["analyze", str(tmp_path / "no.mp4"), "--output", str(tmp_path / "out.mp4")])

    assert code == 1
    assert "not found" in caplog.text
    assert "Traceback" not in caplog.text


def test_the_source_video_cannot_be_overwritten(tmp_path: Path) -> None:
    path = write_video(tmp_path / "in.mp4")
    before = path.read_bytes()

    assert cli.main(["analyze", str(path), "--output", str(path)]) == 1
    assert path.read_bytes() == before
