from pathlib import Path

import numpy as np
import pytest
from builders import measured, write_video

from basira.application.errors import UserError
from basira.application.ports import Image
from basira.domain.detection import ObjectClass
from basira.infrastructure.video.reader import VideoReader
from basira.infrastructure.video.writer import AnnotatedVideoWriter, label_of

MAX_PIXELS = 640 * 480


def read_all(path: Path) -> list[Image]:
    with VideoReader(path, max_frame_pixels=MAX_PIXELS) as reader:
        return list(reader)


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
        with AnnotatedVideoWriter(path, frames_per_second=10.0) as writer:
            for _ in range(4):
                writer.write(gray(), [measured(ObjectClass.CAR)])

        frames = read_all(path)

        assert len(frames) == 4
        assert frames[0].std() > 5, "a gray image with a box is not uniform any more"

    def test_does_not_draw_on_the_original_image(self, tmp_path: Path) -> None:
        image = gray()
        with AnnotatedVideoWriter(tmp_path / "out.mp4", frames_per_second=10.0) as writer:
            writer.write(image, [measured(ObjectClass.CAR)])

        assert np.array_equal(image, gray())

    def test_never_replaces_an_existing_file(self, tmp_path: Path) -> None:
        path = tmp_path / "out.mp4"
        path.write_bytes(b"precious")

        with pytest.raises(UserError, match="already exists"):
            AnnotatedVideoWriter(path, frames_per_second=10.0)

        assert path.read_bytes() == b"precious"

    @pytest.mark.parametrize("name", ["out.avi", "missing-folder/out.mp4"])
    def test_refuses_a_path_it_cannot_write(self, tmp_path: Path, name: str) -> None:
        with pytest.raises(UserError):
            AnnotatedVideoWriter(tmp_path / name, frames_per_second=10.0)

    def test_removes_the_unfinished_file_after_an_error(self, tmp_path: Path) -> None:
        def fail_while_writing() -> None:
            with AnnotatedVideoWriter(tmp_path / "out.mp4", frames_per_second=10.0) as writer:
                writer.write(gray(), [])
                raise ZeroDivisionError

        with pytest.raises(ZeroDivisionError):
            fail_while_writing()

        assert list(tmp_path.iterdir()) == []

    def test_refuses_a_frame_of_another_size(self, tmp_path: Path) -> None:
        """OpenCV would silently drop it, and the result would miss images."""
        with AnnotatedVideoWriter(tmp_path / "out.mp4", frames_per_second=10.0) as writer:
            writer.write(gray(), [])

            with pytest.raises(UserError, match="size"):
                writer.write(gray(height=120), [])

    @pytest.mark.parametrize(
        ("distance_m", "text"), [(4.25, "car 87% 4.2 m"), (None, "car 87%"), (0.0, "car 87% 0.0 m")]
    )
    def test_the_label_shows_the_distance_only_if_it_is_known(
        self, distance_m: float | None, text: str
    ) -> None:
        assert label_of(measured(ObjectClass.CAR, distance_m)) == text

    def test_a_note_stays_visible_on_every_image(self, tmp_path: Path) -> None:
        path = tmp_path / "out.mp4"
        with AnnotatedVideoWriter(path, frames_per_second=10.0, note="UNCALIBRATED") as writer:
            for _ in range(3):
                writer.write(gray(), [])

        assert all(frame[200:].std() > 5 for frame in read_all(path))
