"""Shows the phrases one at a time, in the order the phone will speak them."""

from basira.application.frame_result import FrameResult
from basira.domain.alert import Alert
from basira.domain.hazard import RiskLevel
from basira.infrastructure.video.phrases import phrase_of


class Subtitles:
    def __init__(self, *, duration_ms: int, with_distance: bool) -> None:
        self._duration_ms = duration_ms
        self._with_distance = with_distance
        self._text: str | None = None
        self._ends_at_ms = 0
        self._waiting: Alert | None = None

    def text_for(self, result: FrameResult) -> str | None:
        now_ms = result.captured_at_ms
        if self._text is not None and now_ms >= self._ends_at_ms:
            self._text = None
            if self._waiting is not None:
                self._show(self._waiting, now_ms)

        alert = result.alert
        if alert is not None:
            if self._text is None or alert.level is RiskLevel.URGENT:
                self._show(alert, now_ms)
            elif alert.level is RiskLevel.WARNING:
                self._waiting = alert
        return self._text

    def _show(self, alert: Alert, now_ms: int) -> None:
        self._text = phrase_of(alert, with_distance=self._with_distance)
        self._ends_at_ms = now_ms + self._duration_ms
        self._waiting = None
