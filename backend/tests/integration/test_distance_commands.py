"""Calibrate, then check, with videos whose brightness plays the role of the distance."""

import logging
from pathlib import Path

import numpy as np
import pytest
import yaml
from builders import detected, write_video
from fakes import FakeDetector

from basira import cli
from basira.application.frame_result import FrameResult
from basira.application.ports import DepthMap, Image
from basira.domain.detection import ObjectClass
from basira.infrastructure.video.subtitles import Subtitles
from basira.infrastructure.video.writer import AnnotatedVideoWriter


class WrongCamera:
    """Sees everything twice too far: brightness 20 is 2 m, and it says 4 m."""

    def estimate(self, image: Image) -> DepthMap:
        depth: DepthMap = image[:, :, 0].astype(np.float32) * np.float32(0.2)
        return depth


@pytest.fixture(autouse=True)
def fake_models(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        cli, "build_detector", lambda *_: FakeDetector([detected(ObjectClass.PERSON)])
    )
    monkeypatch.setattr(cli, "build_depth_estimator", lambda *_: WrongCamera())
    monkeypatch.setattr(cli, "_PHONES_DIR", tmp_path / "phones")


def film(folder: Path, names_and_distances: dict[str, float]) -> Path:
    folder.mkdir()
    for name, distance_m in names_and_distances.items():
        brightness = round(distance_m * 10)
        write_video(folder / name, frames=40, brightness=brightness)
    return folder


def calibrate(tmp_path: Path) -> int:
    # A decimal comma is normal in French.
    folder = film(
        tmp_path / "calibration", {"1m.mp4": 1, "2,5m.mp4": 2.5, "5m.mp4": 5, "8m.mp4": 8}
    )
    return cli.main(["calibrate", str(folder), "--phone", "test-phone"])


def test_calibrate_then_check(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    assert calibrate(tmp_path) == 0
    saved = yaml.safe_load((tmp_path / "phones" / "test-phone.yaml").read_text(encoding="utf-8"))
    assert saved["scale"] == pytest.approx(0.5, abs=0.05)
    assert saved["distances_m"] == [1.0, 2.5, 5.0, 8.0]
    assert saved["mean_error"] is None

    clips = film(tmp_path / "check", {"1.5m.mp4": 1.5, "4m.mp4": 4})
    with caplog.at_level(logging.INFO):
        code = cli.main(["check-distance", str(clips), "--phone", "test-phone"])

    assert code == 0
    # Video compression changes the brightness a little, so the numbers are not exactly double.
    assert "| 4.0 | 7.20 | +80% | 4.03 | +1% |" in caplog.text
    assert "goal reached" in caplog.text
    checked = yaml.safe_load((tmp_path / "phones" / "test-phone.yaml").read_text(encoding="utf-8"))
    assert 0 <= checked["mean_error"] < 0.1, "the phone may say meters only after this check"


def test_check_says_when_the_goal_is_missed(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    calibrate(tmp_path)
    wrong_names = film(tmp_path / "check", {"2m.mp4": 4, "3m.mp4": 6})

    with caplog.at_level(logging.INFO):
        cli.main(["check-distance", str(wrong_names), "--phone", "test-phone"])

    assert "goal missed" in caplog.text
    assert "goal reached" not in caplog.text


def test_a_correction_made_with_other_settings_is_refused(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Another image size moves the distances by up to 27%."""
    calibrate(tmp_path)
    path = tmp_path / "phones" / "test-phone.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("518", "252"), encoding="utf-8")

    code = cli.main(["check-distance", str(tmp_path / "calibration"), "--phone", "test-phone"])

    assert code == 1
    assert "calibrate again" in caplog.text


def test_an_existing_correction_is_not_replaced(tmp_path: Path) -> None:
    assert calibrate(tmp_path) == 0

    code = cli.main(["calibrate", str(tmp_path / "calibration"), "--phone", "test-phone"])

    assert code == 1


@pytest.mark.parametrize(
    ("names", "message"),
    [
        ([], "no clip"),
        (["far.mp4"], "far.mp4"),
        (["0m.mp4"], "0m.mp4"),
        (["1m.mp4", "2m.mp4"], "three different"),
    ],
)
def test_a_wrong_folder_is_explained(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, names: list[str], message: str
) -> None:
    folder = film(tmp_path / "clips", dict.fromkeys(names, 2.0))

    assert cli.main(["calibrate", str(folder), "--phone", "test-phone"]) == 1
    assert message in caplog.text


@pytest.mark.parametrize("phone", ["../evil", "My Phone", ""])
def test_a_phone_name_cannot_be_a_path(tmp_path: Path, phone: str) -> None:
    film(tmp_path / "clips", {"1m.mp4": 1})

    assert cli.main(["calibrate", str(tmp_path / "clips"), "--phone", phone]) == 1
    assert not (tmp_path / "phones").exists()


def test_an_unknown_phone_is_explained(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    clips = film(tmp_path / "clips", {"1m.mp4": 1})

    assert cli.main(["check-distance", str(clips), "--phone", "other"]) == 1
    assert "basira setup-distance" in caplog.text


def analyze(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *options: str
) -> tuple[str | None, list[float | None]]:
    """Run `analyze` on a person at 4 m. Return the note and the distances given to the writer."""
    notes: list[str | None] = []
    distances_m: list[float | None] = []

    class SpyWriter(AnnotatedVideoWriter):
        def __init__(
            self,
            path: Path,
            *,
            frames_per_second: float,
            subtitles: Subtitles,
            note: str | None,
        ) -> None:
            super().__init__(
                path, frames_per_second=frames_per_second, subtitles=subtitles, note=note
            )
            notes.append(note)

        def write(self, image: Image, result: FrameResult) -> None:
            super().write(image, result)
            distances_m.extend(item.tracked.distance_m for item in result.objects)

    monkeypatch.setattr(cli, "AnnotatedVideoWriter", SpyWriter)
    video = write_video(tmp_path / "walk.mp4", brightness=40)
    assert cli.main(["analyze", str(video), "--output", str(tmp_path / "out.mp4"), *options]) == 0
    return notes[0], distances_m


def test_analyze_without_a_phone_says_that_distances_are_not_calibrated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    note, distances_m = analyze(tmp_path, monkeypatch)

    assert note == "UNCALIBRATED DISTANCES"
    # The depth model says 7.2 m, but somebody of this size in the image cannot be that far.
    assert distances_m == pytest.approx([5.73] * 5, abs=0.01)


def test_analyze_uses_the_correction_of_the_phone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calibrate(tmp_path)

    note, distances_m = analyze(tmp_path, monkeypatch, "--phone", "test-phone")

    assert note is None
    assert distances_m == pytest.approx([4.0] * 5, abs=0.1)
