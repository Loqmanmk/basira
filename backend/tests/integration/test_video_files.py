from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from builders import alert_for, assessed, frame_result, write_video

from basira.application.errors import UserError
from basira.application.frame_result import AssessedObject
from basira.application.ports import Image
from basira.application.sampling import TimedImage
from basira.domain.alert import DistanceWords
from basira.domain.detection import ObjectClass
from basira.domain.geometry import BoundingBox
from basira.domain.hazard import RiskLevel
from basira.infrastructure.video.reader import VideoReader
from basira.infrastructure.video.subtitles import Subtitles
from basira.infrastructure.video.writer import AnnotatedVideoWriter, draw_result, label_of

MAX_PIXELS = 640 * 480


def read_timed(path: Path) -> list[TimedImage]:
    with VideoReader(path, max_frame_pixels=MAX_PIXELS) as reader:
        return list(reader)


def read_all(path: Path) -> list[Image]:
    return [timed.image for timed in read_timed(path)]


def subtitles() -> Subtitles:
    return Subtitles(duration_ms=2000, words=DistanceWords.METERS)


def gray(height: int = 240, width: int = 320) -> Image:
    return np.full((height, width, 3), 100, dtype=np.uint8)


class TestReader:
    # French file names are normal here.
    @pytest.mark.parametrize("name", ["clip.mp4", "vidéo été.mp4", "CLIP.MP4"])
    def test_reads_every_frame_in_order(self, tmp_path: Path, name: str) -> None:
        frames = read_all(write_video(tmp_path / name, frames=5))

        assert [frame.shape for frame in frames] == [(240, 320, 3)] * 5
        brightness = [float(frame.mean()) for frame in frames]
        assert brightness == sorted(brightness)

    def test_gives_the_time_of_each_image(self, tmp_path: Path) -> None:
        timed = read_timed(write_video(tmp_path / "clip.mp4", frames=4))

        assert [image.captured_at_ms for image in timed] == [0, 100, 200, 300]

    def test_gives_the_frame_rate(self, tmp_path: Path) -> None:
        path = write_video(tmp_path / "clip.mp4")

        with VideoReader(path, max_frame_pixels=MAX_PIXELS) as reader:
            assert reader.frames_per_second == pytest.approx(10.0)

    def test_refuses_a_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(UserError, match="not found"):
            read_all(tmp_path / "clip.mp4")

    def test_refuses_another_file_type(self, tmp_path: Path) -> None:
        path = tmp_path / "clip.txt"
        path.write_text("hello")

        with pytest.raises(UserError, match="type"):
            read_all(path)

    def test_refuses_a_file_that_is_not_a_video(self, tmp_path: Path) -> None:
        path = tmp_path / "clip.mp4"
        path.write_bytes(b"not a video" * 1000)

        with pytest.raises(UserError, match="cannot read"):
            read_all(path)

    def test_refuses_images_that_are_too_large(self, tmp_path: Path) -> None:
        path = write_video(tmp_path / "clip.mp4", width=800, height=600)

        with pytest.raises(UserError, match="too large"):
            read_all(path)


class TestWriter:
    def test_the_result_can_be_read_back_with_visible_boxes(self, tmp_path: Path) -> None:
        path = tmp_path / "résultat.mp4"
        with AnnotatedVideoWriter(path, frames_per_second=10.0, subtitles=subtitles()) as writer:
            for _ in range(4):
                writer.write(gray(), frame_result(assessed(ObjectClass.CAR)))

        frames = read_all(path)

        assert len(frames) == 4
        assert frames[0].std() > 5, "a gray image with a box is not uniform any more"

    def test_does_not_draw_on_the_original_image(self, tmp_path: Path) -> None:
        image = gray()
        with AnnotatedVideoWriter(
            tmp_path / "out.mp4", frames_per_second=10.0, subtitles=subtitles()
        ) as writer:
            writer.write(image, frame_result(assessed(ObjectClass.CAR)))

        assert np.array_equal(image, gray())

    def test_never_replaces_an_existing_file(self, tmp_path: Path) -> None:
        path = tmp_path / "out.mp4"
        path.write_bytes(b"precious")

        with pytest.raises(UserError, match="already exists"):
            AnnotatedVideoWriter(path, frames_per_second=10.0, subtitles=subtitles())

        assert path.read_bytes() == b"precious"

    @pytest.mark.parametrize("name", ["out.avi", "missing-folder/out.mp4"])
    def test_refuses_a_path_it_cannot_write(self, tmp_path: Path, name: str) -> None:
        with pytest.raises(UserError):
            AnnotatedVideoWriter(tmp_path / name, frames_per_second=10.0, subtitles=subtitles())

    def test_removes_the_unfinished_file_after_an_error(self, tmp_path: Path) -> None:
        def fail_while_writing() -> None:
            with AnnotatedVideoWriter(
                tmp_path / "out.mp4", frames_per_second=10.0, subtitles=subtitles()
            ) as writer:
                writer.write(gray(), frame_result())
                raise ZeroDivisionError

        with pytest.raises(ZeroDivisionError):
            fail_while_writing()

        assert list(tmp_path.iterdir()) == []

    def test_refuses_a_frame_of_another_size(self, tmp_path: Path) -> None:
        """OpenCV would silently drop it, and the result would miss images."""
        with AnnotatedVideoWriter(
            tmp_path / "out.mp4", frames_per_second=10.0, subtitles=subtitles()
        ) as writer:
            writer.write(gray(), frame_result())

            with pytest.raises(UserError, match="size"):
                writer.write(gray(height=120), frame_result())

    @pytest.mark.parametrize(
        ("distance_m", "level", "text"),
        [
            (4.25, RiskLevel.IGNORE, "car 4.2 m"),
            (None, RiskLevel.IGNORE, "car"),
            (1.0, RiskLevel.URGENT, "URGENT car 1.0 m"),
        ],
    )
    def test_the_label_names_the_level_and_the_known_distance(
        self, distance_m: float | None, level: RiskLevel, text: str
    ) -> None:
        """The level is also written, because a color alone is not readable by everyone."""
        assert label_of(assessed(ObjectClass.CAR, distance_m, level)) == text

    def test_the_phrase_is_shown_at_the_bottom(self, tmp_path: Path) -> None:
        path = tmp_path / "out.mp4"
        alert = alert_for(ObjectClass.CAR, RiskLevel.URGENT)
        with AnnotatedVideoWriter(path, frames_per_second=10.0, subtitles=subtitles()) as writer:
            writer.write(gray(), frame_result())
            writer.write(gray(), frame_result(alert=alert, at_ms=100))

        silent, spoken = read_all(path)
        assert silent[200:].std() < 5
        assert spoken[200:].std() > 5

    def test_a_note_stays_visible_on_every_image(self, tmp_path: Path) -> None:
        path = tmp_path / "out.mp4"
        with AnnotatedVideoWriter(
            path, frames_per_second=10.0, subtitles=subtitles(), note="UNCALIBRATED"
        ) as writer:
            for _ in range(3):
                writer.write(gray(), frame_result())

        # At the top, so that it never hides the phrase at the bottom.
        assert all(frame[:30].std() > 5 for frame in read_all(path))


def test_the_note_never_hides_the_label_of_an_object() -> None:
    """A box in the top left corner is common: a bus often fills the whole image."""
    urgent_bus = assessed(ObjectClass.BUS, 10.0, RiskLevel.URGENT)
    whole_image = BoundingBox(x_min=0.0, y_min=0.0, x_max=1.0, y_max=0.9)
    urgent_bus = AssessedObject(replace(urgent_bus.tracked, box=whole_image), RiskLevel.URGENT)

    drawn = draw_result(gray(), frame_result(urgent_bus), subtitle=None, note="UNCALIBRATED")

    # The label of the bus has the red background of the urgent level, in blue-green-red order.
    assert tuple(drawn[3, 3]) == (60, 60, 255)


def test_the_most_serious_box_is_drawn_on_top() -> None:
    same_box = BoundingBox(x_min=0.2, y_min=0.2, x_max=0.8, y_max=0.8)
    urgent = assessed(ObjectClass.CAR, 1.0, RiskLevel.URGENT)
    ignored = assessed(ObjectClass.PERSON, 9.0, RiskLevel.IGNORE)
    objects = [
        AssessedObject(replace(item.tracked, box=same_box), item.level)
        for item in (urgent, ignored)
    ]

    drawn = draw_result(gray(), frame_result(*objects), subtitle=None, note=None)

    # The left edge of the box, in the middle of its height: red, not grey.
    assert tuple(drawn[120, 64]) == (60, 60, 255)
