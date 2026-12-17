"""Writes a copy of a video with the detected objects drawn on it."""

from pathlib import Path
from types import TracebackType
from typing import Self

import cv2

from basira.application.errors import UserError
from basira.application.frame_result import AssessedObject, FrameResult
from basira.application.ports import Image
from basira.domain.hazard import RiskLevel
from basira.infrastructure.video.subtitles import Subtitles

# In blue-green-red order.
_LEVEL_COLORS = {
    RiskLevel.URGENT: (60, 60, 255),
    RiskLevel.WARNING: (0, 165, 255),
    RiskLevel.INFORMATION: (255, 200, 80),
    RiskLevel.IGNORE: (190, 190, 190),
}
_BLACK = (0, 0, 0)
_WHITE = (255, 255, 255)
_FONT = cv2.FONT_HERSHEY_SIMPLEX
# Sizes that stay readable on both small and 4K videos.
_REFERENCE_HEIGHT_PX = 720


def label_of(item: AssessedObject) -> str:
    """Name the level in words too, because a color alone is not readable by everyone."""
    words = [item.tracked.object_class.replace("_", " ")]
    if item.level > RiskLevel.IGNORE:
        words.insert(0, item.level.name)
    if item.tracked.distance_m is not None:
        words.append(f"{item.tracked.distance_m:.1f} m")
    return " ".join(words)


def draw_result(
    image: Image, result: FrameResult, *, subtitle: str | None, note: str | None
) -> Image:
    """Return a copy of the image with the objects, the phrase and the permanent note."""
    drawn = image.copy()
    height, width = image.shape[:2]
    scale = max(height / _REFERENCE_HEIGHT_PX, 0.5)
    # The most serious objects are drawn last, on top of the others.
    for item in sorted(result.objects, key=lambda item: item.level):
        box = item.tracked.box
        left, top = round(box.x_min * width), round(box.y_min * height)
        corner = (round(box.x_max * width), round(box.y_max * height))
        color = _LEVEL_COLORS[item.level]
        thickness = max(round((4 if item.level >= RiskLevel.WARNING else 2) * scale), 1)
        cv2.rectangle(drawn, (left, top), corner, color, thickness)
        _draw_text(drawn, label_of(item), (left, top), 0.6 * scale, _BLACK, color)
    if note is not None:
        # Top right: labels start on the left of their box, and the phrase is at the bottom.
        size = 0.6 * scale
        (note_width, _), _ = cv2.getTextSize(note, _FONT, size, max(round(2 * size), 1))
        _draw_text(
            drawn, note, (width - note_width, 0), size, _BLACK, _LEVEL_COLORS[RiskLevel.WARNING]
        )
    if subtitle is not None:
        _draw_text(
            drawn, subtitle, (round(20 * scale), height - round(20 * scale)), scale, _WHITE, _BLACK
        )
    return drawn


def _draw_text(
    image: Image,
    text: str,
    bottom_left: tuple[int, int],
    size: float,
    color: tuple[int, int, int],
    background: tuple[int, int, int],
) -> None:
    thickness = max(round(2 * size), 1)
    (text_width, text_height), baseline = cv2.getTextSize(text, _FONT, size, thickness)
    left = bottom_left[0]
    # Moves down when there is no room above.
    bottom = max(bottom_left[1], text_height + baseline)
    top = bottom - text_height - baseline
    cv2.rectangle(image, (left, top), (left + text_width, bottom), background, cv2.FILLED)
    cv2.putText(image, text, (left, bottom - baseline), _FONT, size, color, thickness, cv2.LINE_AA)


class AnnotatedVideoWriter:
    """Creates the file at the first image. After an error, no unfinished file stays."""

    def __init__(
        self,
        path: Path,
        *,
        frames_per_second: float,
        subtitles: Subtitles,
        note: str | None = None,
    ) -> None:
        if path.suffix.lower() != ".mp4":
            raise UserError(f"the result must be an .mp4 file: {path}")
        if path.exists():
            raise UserError(f"{path} already exists. Choose another name or delete it.")
        if not path.parent.is_dir():
            raise UserError(f"this folder does not exist: {path.parent}")
        self._path = path
        self._frames_per_second = frames_per_second
        self._subtitles = subtitles
        self._note = note
        self._writer: cv2.VideoWriter | None = None
        self._size: tuple[int, int] | None = None

    def write(self, image: Image, result: FrameResult) -> None:
        size = (image.shape[1], image.shape[0])
        if self._writer is None:
            self._writer = self._open(size)
            self._size = size
        if size != self._size:
            raise UserError(f"the image size changed in the video: {self._size} then {size}")
        subtitle = self._subtitles.text_for(result)
        self._writer.write(draw_result(image, result, subtitle=subtitle, note=self._note))

    def _open(self, size: tuple[int, int]) -> cv2.VideoWriter:
        fourcc = cv2.VideoWriter.fourcc(*"mp4v")
        writer = cv2.VideoWriter(
            str(self._path), cv2.CAP_FFMPEG, fourcc, self._frames_per_second, size
        )
        if not writer.isOpened():
            raise UserError(f"cannot write the video: {self._path}")
        return writer

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._writer is None:
            return
        self._writer.release()
        if error_type is not None:
            self._path.unlink(missing_ok=True)
