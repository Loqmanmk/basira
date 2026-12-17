from itertools import pairwise

import numpy as np
import pytest

from basira.application.sampling import TimedImage, sample

IMAGE = np.zeros((2, 2, 3), dtype=np.uint8)


def kept_times(source_fps: float, target_fps: float, seconds: float = 2) -> list[int]:
    times = [round(i * 1000 / source_fps) for i in range(round(seconds * source_fps))]
    images = (TimedImage(time_ms, IMAGE) for time_ms in times)
    return [image.captured_at_ms for image in sample(images, images_per_second=target_fps)]


@pytest.mark.parametrize("source_fps", [24.0, 29.97, 30.0, 60.0])
def test_keeps_ten_images_per_second(source_fps: float) -> None:
    times = kept_times(source_fps, 10)

    assert len(times) == 20
    gaps = [later - earlier for earlier, later in pairwise(times)]
    assert min(gaps) > 60
    assert max(gaps) < 145


def test_keeps_everything_when_the_video_is_slower() -> None:
    assert len(kept_times(5.0, 10)) == 10


def test_a_pause_in_the_video_is_not_followed_by_a_burst() -> None:
    """Phones do not record at a constant speed."""
    times = [0, 100, 5000, 5033, 5066, 5100]
    images = (TimedImage(time_ms, IMAGE) for time_ms in times)

    kept = [image.captured_at_ms for image in sample(images, images_per_second=10)]

    assert kept == [0, 100, 5000, 5100]
