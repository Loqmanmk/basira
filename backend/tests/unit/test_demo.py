"""The demo screen shows what the AI sees, on the laptop only, and keeps nothing."""

import numpy as np
from builders import alert_for, frame_result

from basira.application.frame_result import FrameResult
from basira.application.ports import Image
from basira.domain.alert import DistanceWords
from basira.domain.detection import ObjectClass
from basira.domain.hazard import RiskLevel
from basira.infrastructure.video.demo import DemoFeed, ShownProcessor
from basira.infrastructure.video.subtitles import Subtitles


class HandClock:
    def __init__(self) -> None:
        self.at_ms = 0

    def now_ms(self) -> int:
        return self.at_ms


def feed(clock: HandClock) -> DemoFeed:
    subtitles = Subtitles(duration_ms=2000, words=DistanceWords.NONE)
    return DemoFeed(subtitles=subtitles, note="DEMO", clock=clock, stale_ms=1500)


def picture() -> Image:
    return np.full((540, 960, 3), 200, dtype=np.uint8)


def shown(source: DemoFeed) -> Image:
    drawn = source.next_picture()
    assert drawn is not None
    return drawn


def test_it_waits_for_the_phone_with_a_dark_screen() -> None:
    assert shown(feed(HandClock())).mean() < 60


def test_it_shows_the_image_with_the_phrase_and_the_demo_label() -> None:
    source = feed(HandClock())
    alert = alert_for(ObjectClass.CAR, RiskLevel.WARNING)
    source.show(picture(), frame_result(alert=alert, at_ms=0))

    drawn = shown(source)

    assert (drawn[200, 480] == 200).all(), "the image itself is shown"
    assert (drawn[:30, -80:] != 200).any(), "the demo label, top right"
    assert (drawn[-60:, :400] != 200).any(), "the phrase, at the bottom"


def test_the_same_image_is_not_drawn_twice() -> None:
    source = feed(HandClock())
    source.show(picture(), frame_result(alert=None, at_ms=0))
    shown(source)

    assert source.next_picture() is None


def test_an_old_image_leaves_the_screen_when_the_phone_is_gone() -> None:
    """A frozen street image would look like a working assistant."""
    clock = HandClock()
    source = feed(clock)
    source.show(picture(), frame_result(alert=None, at_ms=0))
    shown(source)

    clock.at_ms = 1600

    assert shown(source).mean() < 60


def test_the_answer_for_the_phone_is_unchanged() -> None:
    expected = frame_result(alert=alert_for(ObjectClass.CAR, RiskLevel.URGENT), at_ms=5)

    class Inner:
        def process(self, image: Image, *, captured_at_ms: int) -> FrameResult:
            return expected

    source = feed(HandClock())
    processor = ShownProcessor(Inner(), source)

    assert processor.process(picture(), captured_at_ms=5) is expected
    assert (shown(source)[200, 480] == 200).all(), "the street, not the waiting screen"
