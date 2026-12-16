"""Simple replacements for the real adapters."""


class FakeClock:
    """A clock that moves only when the test says so."""

    def __init__(self, now_ms: int = 0) -> None:
        self.time_ms = now_ms

    def now_ms(self) -> int:
        return self.time_ms
