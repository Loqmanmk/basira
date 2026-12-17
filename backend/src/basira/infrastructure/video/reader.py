"""Reads the images of a video file, after checking the file."""

import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Self

import cv2
import numpy as np

from basira.application.errors import UserError
from basira.application.sampling import TimedImage

_ACCEPTED_TYPES = {".mp4", ".mov"}

_logger = logging.getLogger(__name__)


class VideoReader:
    def __init__(self, path: Path, *, max_frame_pixels: int) -> None:
        if not path.is_file():
            raise UserError(f"video not found: {path}")
        if path.suffix.lower() not in _ACCEPTED_TYPES:
            raise UserError(f"unsupported video type {path.suffix!r}. Use {_ACCEPTED_TYPES}")
        self._path = path
        self._capture = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
        try:
            self._check(max_frame_pixels)
        except UserError:
            self._capture.release()
            raise

    def _check(self, max_frame_pixels: int) -> None:
        if not self._capture.isOpened():
            raise UserError(f"cannot read this video: {self._path}")
        width = self._capture.get(cv2.CAP_PROP_FRAME_WIDTH)
        height = self._capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
        if width * height > max_frame_pixels:
            raise UserError(f"images are too large: {width:.0f}x{height:.0f}")
        self.frames_per_second: float = self._capture.get(cv2.CAP_PROP_FPS)
        # Also refuses NaN, which is never greater than zero.
        if not self.frames_per_second > 0:
            raise UserError(f"cannot read the frame rate of this video: {self._path}")

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self._capture.release()

    def __iter__(self) -> Iterator[TimedImage]:
        expected = int(self._capture.get(cv2.CAP_PROP_FRAME_COUNT))
        count = 0
        time_ms = 0
        while True:
            # OpenCV applies the rotation that phones store in the file.
            is_read, image = self._capture.read()
            if not is_read:
                break
            count += 1
            # The real time of each image: phones do not record at a constant speed.
            time_ms = max(round(self._capture.get(cv2.CAP_PROP_POS_MSEC)), time_ms)
            yield TimedImage(time_ms, np.asarray(image, dtype=np.uint8))
        if count < expected:
            # The same answer means "end" and "damaged", so a shorter video must be visible.
            _logger.warning("video shorter than announced frames=%d announced=%d", count, expected)
