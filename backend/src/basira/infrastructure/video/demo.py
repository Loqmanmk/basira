"""The demo screen: a window on the laptop that shows what the AI sees and what the phone says.

A window, not a web page: nothing new is open on the network. Only the newest image is kept, in
memory, and it leaves the screen when the phone is gone.
"""

import threading
from typing import Protocol

import cv2
import numpy as np

from basira.application.frame_result import FrameResult
from basira.application.ports import Clock, Image
from basira.infrastructure.video.subtitles import Subtitles
from basira.infrastructure.video.writer import draw_result

_TITLE = "Basira"
_REFRESH_MS = 15
_WAITING_SIZE = (540, 960, 3)
# The night color of the phone app, in blue-green-red order.
_NIGHT = (56, 23, 18)
_WHITE = (255, 255, 255)
_WAITING_TEXT = "En attente du téléphone"


class DemoFeed:
    """Between the AI, which gives images, and the window, which takes the newest one."""

    def __init__(self, *, subtitles: Subtitles, note: str, clock: Clock, stale_ms: int) -> None:
        self._subtitles = subtitles
        self._note = note
        self._clock = clock
        self._stale_ms = stale_ms
        self._lock = threading.Lock()
        self._newest: tuple[Image, FrameResult, str | None] | None = None
        self._received_at_ms: int | None = None
        self._waiting = False

    def show(self, image: Image, result: FrameResult) -> None:
        """Called by the AI thread: quick, because the drawing is left to the window."""
        subtitle = self._subtitles.text_for(result)
        with self._lock:
            self._newest = (image, result, subtitle)
            self._received_at_ms = self._clock.now_ms()
            self._waiting = False

    def next_picture(self) -> Image | None:
        """The next picture to put on the screen, or nothing when it did not change."""
        with self._lock:
            newest, self._newest = self._newest, None
            if newest is None:
                if self._waiting or self._is_fresh():
                    return None
                self._waiting = True
        if newest is None:
            return _waiting_picture()
        image, result, subtitle = newest
        return draw_result(image, result, subtitle=subtitle, note=self._note)

    def _is_fresh(self) -> bool:
        return (
            self._received_at_ms is not None
            and self._clock.now_ms() - self._received_at_ms < self._stale_ms
        )


def _waiting_picture() -> Image:
    picture: Image = np.full(_WAITING_SIZE, _NIGHT, dtype=np.uint8)
    middle = (40, _WAITING_SIZE[0] // 2)
    cv2.putText(picture, _WAITING_TEXT, middle, cv2.FONT_HERSHEY_SIMPLEX, 1, _WHITE, 2, cv2.LINE_AA)
    return picture


class _Processor(Protocol):
    def process(self, image: Image, *, captured_at_ms: int) -> FrameResult: ...


class ShownProcessor:
    """Gives every answer unchanged, and shows it on the demo screen."""

    def __init__(self, processor: _Processor, feed: DemoFeed) -> None:
        self._processor = processor
        self._feed = feed

    def process(self, image: Image, *, captured_at_ms: int) -> FrameResult:
        result = self._processor.process(image, captured_at_ms=captured_at_ms)
        self._feed.show(image, result)
        return result


def open_demo_window(feed: DemoFeed) -> None:
    """Show the feed until the program ends. OpenCV needs one thread for the whole window."""

    def run() -> None:
        cv2.namedWindow(_TITLE, cv2.WINDOW_NORMAL)
        while True:
            picture = feed.next_picture()
            if picture is not None:
                cv2.imshow(_TITLE, picture)
            cv2.waitKey(_REFRESH_MS)

    threading.Thread(target=run, daemon=True, name="demo-window").start()
