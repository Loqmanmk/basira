"""Takes from a recorded video only the images that the live app would have time to process."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from basira.application.ports import Image

_MS_PER_S = 1000


@dataclass(frozen=True, slots=True)
class TimedImage:
    captured_at_ms: int
    image: Image


def sample(images: Iterable[TimedImage], *, images_per_second: float) -> Iterator[TimedImage]:
    interval_ms = _MS_PER_S / images_per_second
    due_ms = 0.0
    for image in images:
        if image.captured_at_ms < round(due_ms):
            continue
        yield image
        due_ms += interval_ms
        if due_ms <= image.captured_at_ms:
            # The video was slower, or had a pause. Do not catch up with a burst.
            due_ms = image.captured_at_ms + interval_ms
