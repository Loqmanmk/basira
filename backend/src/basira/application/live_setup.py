"""Compares the camera with a tape, live: the phone films, and the laptop asks for each mark."""

import threading
from collections.abc import Callable, Iterable
from statistics import median

from basira.application.errors import UserError
from basira.application.frame_result import FrameResult
from basira.application.ports import Image
from basira.domain.calibration import Measure

_MS_PER_S = 1000


class LiveMeasurer:
    """Takes the place of the alerts during the setup: it measures the helper, and stays silent.

    `process` runs in the thread of the server, and `collect` in the thread of the questions.
    """

    def __init__(
        self, measure_image: Callable[[Image], float | None], *, needed: int, timeout_ms: int
    ) -> None:
        self._measure_image = measure_image
        self._needed = needed
        self._timeout_s = timeout_ms / _MS_PER_S
        self._changed = threading.Condition()
        self._distances_m: list[float] | None = None
        """`None` between two questions: the helper is walking to the next mark."""

    def process(self, image: Image, *, captured_at_ms: int) -> FrameResult:
        with self._changed:
            # An image that arrived before the question must not count, even if it ends after.
            distances_m = self._distances_m
        distance_m = self._measure_image(image)
        if distance_m is not None and distances_m is not None:
            with self._changed:
                distances_m.append(distance_m)
                self._changed.notify_all()
        return FrameResult(
            captured_at_ms=captured_at_ms, objects=[], alert=None, around=[], step_s={}
        )

    def collect(self) -> float:
        """Wait for enough images of the helper, and return the median distance in meters."""
        distances_m: list[float] = []
        with self._changed:
            self._distances_m = distances_m
            is_done = self._changed.wait_for(
                lambda: len(distances_m) >= self._needed, timeout=self._timeout_s
            )
            self._distances_m = None
            if not is_done:
                raise UserError(
                    f"the person was measured in only {len(distances_m)} images. Check that "
                    "Basira is started on the phone, and that the person is in the middle of "
                    "the picture"
                )
            return median(distances_m[: self._needed])


def measure_at(
    distances_m: Iterable[float],
    *,
    ask: Callable[[str], None],
    collect: Callable[[], float],
    tell: Callable[[Measure], None],
) -> list[Measure]:
    """Ask for each distance, and ask again until it is measured. Each measure is told at once."""
    measures = []
    for real_m in distances_m:
        question = f"Put the person at {real_m:g} m from the phone, facing it. Then press Enter."
        ask(question)
        while True:
            try:
                measure = Measure(real_m=real_m, measured_m=collect())
                break
            except UserError as error:
                ask(f"Not measured: {error}.\n{question}")
        tell(measure)
        measures.append(measure)
    return measures
