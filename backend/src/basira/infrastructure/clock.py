"""The real time of the laptop."""

import time

_NS_PER_MS = 1_000_000


class SystemClock:
    """A clock that never goes backwards, even when the time of day is changed.

    `perf_counter` and not `monotonic`: on Windows, `monotonic` moves in steps of about 15 ms.
    """

    def now_ms(self) -> int:
        return time.perf_counter_ns() // _NS_PER_MS
