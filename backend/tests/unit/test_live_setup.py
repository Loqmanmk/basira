"""Measuring the helper live, through the phone, one tape distance after the other."""

import threading
from collections.abc import Iterator

import numpy as np
import pytest

from basira.application.errors import UserError
from basira.application.live_setup import LiveMeasurer, measure_at
from basira.domain.calibration import Measure

IMAGE = np.zeros((4, 4, 3), dtype=np.uint8)


def live(distances_m: Iterator[float | None], *, timeout_ms: int = 5000) -> LiveMeasurer:
    return LiveMeasurer(lambda _: next(distances_m), needed=3, timeout_ms=timeout_ms)


def film(measurer: LiveMeasurer, stop: threading.Event) -> None:
    """Plays the phone: images keep coming until the end."""
    try:
        while not stop.wait(0.001):
            measurer.process(IMAGE, captured_at_ms=0)
    except StopIteration:
        pass


def collect(measurer: LiveMeasurer) -> float:
    stop = threading.Event()
    phone = threading.Thread(target=film, args=(measurer, stop))
    phone.start()
    try:
        return measurer.collect()
    finally:
        stop.set()
        phone.join()


def test_the_phone_stays_silent_during_the_setup() -> None:
    result = live(iter([1.0])).process(IMAGE, captured_at_ms=7)

    assert (result.captured_at_ms, result.alert, list(result.around)) == (7, None, [])


def test_gives_the_median_and_skips_images_without_the_helper() -> None:
    assert collect(live(iter([2.0, None, 9.0, None, 2.2]))) == pytest.approx(2.2)


def test_images_from_before_the_question_do_not_count() -> None:
    """The helper was still at the last mark, or walking."""
    measurer = live(iter([9.0, 9.0, 9.0, 2.0, 2.0, 2.0]))
    for _ in range(3):
        measurer.process(IMAGE, captured_at_ms=0)

    assert collect(measurer) == pytest.approx(2.0)


def test_nobody_in_view_is_explained() -> None:
    measurer = live(iter([None] * 100_000), timeout_ms=50)

    with pytest.raises(UserError, match="middle of the picture"):
        collect(measurer)


def test_each_distance_is_asked_and_a_failed_one_is_asked_again() -> None:
    questions: list[str] = []
    answers: list[float | UserError] = [1.4, UserError("nobody"), 2.8]

    def collect_next() -> float:
        answer = answers.pop(0)
        if isinstance(answer, UserError):
            raise answer
        return answer

    told: list[Measure] = []
    measures = measure_at([1.0, 2.5], ask=questions.append, collect=collect_next, tell=told.append)

    assert [(m.real_m, m.measured_m) for m in measures] == [(1.0, 1.4), (2.5, 2.8)]
    assert told == measures, "shown at once, so a strange one is noticed early"
    assert len(questions) == 3
    assert "1 m" in questions[0]
    assert "2.5 m" in questions[1]
    assert "nobody" in questions[2]
    assert "2.5 m" in questions[2]
