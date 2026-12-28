"""The slope of noisy measures over time."""

from collections.abc import Iterable
from itertools import combinations
from statistics import median


def median_slope(points: Iterable[tuple[int, float]]) -> float:
    """Return the median slope between all pairs (Theil-Sen): a few wrong measures barely count.

    The points are `(time, value)` in the order of time, and at least two times must differ.
    """
    return median(
        (later - earlier) / (later_at - earlier_at)
        for (earlier_at, earlier), (later_at, later) in combinations(points, 2)
        if later_at > earlier_at
    )
