"""Writes a copy of a video with the detected objects drawn on it."""

from collections.abc import Sequence
from pathlib import Path
from types import TracebackType
from typing import Self

import cv2

from basira.application.errors import UserError
from basira.application.ports import Image
from basira.domain.detection import MeasuredDetection

_BOX_COLOR = (0, 220, 255)  # yellow, in blue-green-red order
_TEXT_COLOR = (0, 0, 0)
_FONT = cv2.FONT_HERSHEY_SIMPLEX
# Sizes that stay readable on both small and 4K videos.
_REFERENCE_HEIGHT_PX = 720


def label_of(item: MeasuredDetection) -> str:
    detection = item.detection
    label = f"{detection.object_class.replace('_', ' ')} {detection.confidence:.0%}"
    return label if item.distance_m is None else f"{label} {item.distance_m:.1f} m"


def draw_objects(image: Image, objects: Sequence[MeasuredDetection], note: str | None) -> Image:
    """Return a copy of the image with one labelled box per object."""
    result = image.copy()
    height, width = image.shape[:2]
    scale = max(height / _REFERENCE_HEIGHT_PX, 0.5)
    thickness = max(round(2 * scale), 1)
    for item in objects:
        box = item.detection.box
        left, top = round(box.x_min * width), round(box.y_min * height)
        right, bottom = round(box.x_max * width), round(box.y_max * height)
        cv2.rectangle(result, (left, top), (right, bottom), _BOX_COLOR, thickness)

        label = label_of(item)
        (text_width, text_height), baseline = cv2.getTextSize(label, _FONT, 0.6 * scale, thickness)
        # Above the box, or inside it when the box touches the top of the image.
        text_bottom = max(top, text_height + baseline)
        cv2.rectangle(
            result,
            (left, text_bottom - text_height - baseline),
            (left + text_width, text_bottom),
            _BOX_COLOR,
            cv2.FILLED,
        )
        origin = (left, text_bottom - baseline)
        cv2.putText(result, label, origin, _FONT, 0.6 * scale, _TEXT_COLOR, thickness, cv2.LINE_AA)
    if note is not None:
        origin = (round(10 * scale), height - round(15 * scale))
        cv2.putText(result, note, origin, _FONT, scale, _BOX_COLOR, thickness, cv2.LINE_AA)
    return result


class AnnotatedVideoWriter:
    """Creates the file at the first image. After an error, no unfinished file stays."""

    def __init__(self, path: Path, *, frames_per_second: float, note: str | None = None) -> None:
        if path.suffix.lower() != ".mp4":
            raise UserError(f"the result must be an .mp4 file: {path}")
        if path.exists():
            raise UserError(f"{path} already exists. Choose another name or delete it.")
        if not path.parent.is_dir():
            raise UserError(f"this folder does not exist: {path.parent}")
        self._path = path
        self._frames_per_second = frames_per_second
        self._note = note
        self._writer: cv2.VideoWriter | None = None
        self._size: tuple[int, int] | None = None

    def write(self, image: Image, objects: Sequence[MeasuredDetection]) -> None:
        size = (image.shape[1], image.shape[0])
        if self._writer is None:
            self._writer = self._open(size)
            self._size = size
        if size != self._size:
            raise UserError(f"the image size changed in the video: {self._size} then {size}")
        self._writer.write(draw_objects(image, objects, self._note))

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
