from collections.abc import Iterator

import numpy as np
import pytest
from builders import detected
from fakes import FakeDetector, FakeSink

from basira.application.analyze_video import analyze_video
from basira.application.errors import UserError
from basira.application.ports import Image
from basira.domain.detection import ObjectClass


def images(count: int) -> Iterator[Image]:
    for value in range(count):
        yield np.full((4, 4, 3), value, dtype=np.uint8)


def test_every_image_is_written_with_its_detections() -> None:
    detections = [detected(ObjectClass.CAR), detected(ObjectClass.PERSON)]
    sink = FakeSink()

    report = analyze_video(images(3), FakeDetector(detections), sink)

    assert [int(image[0, 0, 0]) for image, _ in sink.written] == [0, 1, 2]
    assert all(written == detections for _, written in sink.written)
    assert report.frame_count == 3
    assert report.detections_by_class == {ObjectClass.CAR: 3, ObjectClass.PERSON: 3}


def test_each_step_is_timed_separately() -> None:
    # Start and end of: read, detect, write. Then the read that finds the end of the video.
    moments = iter([0.0, 0.001, 0.001, 0.021, 0.021, 0.026, 0.026, 0.027])

    report = analyze_video(images(1), FakeDetector(), FakeSink(), timer=lambda: next(moments))

    assert report.read_ms.mean == pytest.approx(1.0)
    assert report.detect_ms.mean == pytest.approx(20.0)
    assert report.detect_ms.p95 == pytest.approx(20.0)
    assert report.write_ms.mean == pytest.approx(5.0)


def test_a_video_without_images_is_an_error() -> None:
    with pytest.raises(UserError, match="no image"):
        analyze_video(images(0), FakeDetector(), FakeSink())
