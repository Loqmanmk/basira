"""What the use cases need from the outside world."""

from typing import Protocol


class Clock(Protocol):
    def now_ms(self) -> int:
        """Return a time that never goes backwards. Its zero has no meaning."""
        ...
