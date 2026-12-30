"""`basira evaluate`: what was said, compared with the dangers marked by a person."""

import logging
from pathlib import Path

import pytest
from builders import detected, write_video
from fakes import FakeDepthEstimator, FakeDetector, FakeTracker

from basira import cli
from basira.domain.detection import ObjectClass

MARKS = """
clips:
  street:
    source: filmed by the author
    events:
      - start_s: 0.0
        end_s: 2.0
        objects: [person]
        zones: [center]
        required: true
        urgent: {urgent}
        note: a man ahead
      - start_s: 0.0
        end_s: 2.0
        objects: [stairs]
        zones: [center]
        required: true
        urgent: false
        note: a few steps
"""


@pytest.fixture
def folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A video where a person stands at 1 m, and stairs that the detector does not see."""
    monkeypatch.setattr(
        cli, "build_detector", lambda *_: FakeDetector([detected(ObjectClass.PERSON)])
    )
    monkeypatch.setattr(cli, "build_depth_estimator", lambda *_: FakeDepthEstimator(1.0))
    monkeypatch.setattr(cli, "build_tracker", lambda *_: FakeTracker())
    write_video(tmp_path / "street.mp4", frames=20)
    return tmp_path


def evaluate(folder: Path, marks: str) -> int:
    file = folder / "marks.yaml"
    file.write_text(marks, encoding="utf-8")
    return cli.main(["evaluate", str(file), "--videos", str(folder)])


def test_the_result_shows_what_was_caught_and_what_was_missed(
    folder: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        assert evaluate(folder, MARKS.format(urgent="true")) == 0

    assert "phrase='Stop. Personne devant': correct" in caplog.text
    assert "MISSED time=0.0-2.0 a few steps" in caplog.text
    assert "dangers caught=1 of 2" in caplog.text
    assert "urgent dangers caught=1 of 1" in caplog.text
    assert "false urgent alerts=0" in caplog.text
    assert "function=people caught=1/1 true alerts=1/1 goal: not enough dangers" in caplog.text
    assert "function=stairs caught=0/1 true alerts=0/0 goal: not reached" in caplog.text


def test_an_urgent_alert_for_a_calm_event_is_reported(
    folder: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        evaluate(folder, MARKS.format(urgent="false"))

    assert "too strong" in caplog.text
    assert "false urgent alerts=1" in caplog.text


def test_no_copy_of_the_video_is_written(folder: Path) -> None:
    evaluate(folder, MARKS.format(urgent="true"))

    assert {file.name for file in folder.iterdir()} == {"street.mp4", "marks.yaml"}


def test_a_missing_video_is_explained_before_the_work(
    folder: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (folder / "street.mp4").unlink()

    assert evaluate(folder, MARKS.format(urgent="true")) == 1
    assert "street.mp4" in caplog.text
