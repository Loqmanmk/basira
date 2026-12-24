"""The subtitles follow the same order as the voice of the phone will."""

import pytest
from builders import alert_for, frame_result

from basira.domain.alert import Alert, DistanceWords
from basira.domain.detection import ObjectClass
from basira.domain.hazard import RiskLevel
from basira.infrastructure.video.subtitles import Subtitles

STAIRS = alert_for(ObjectClass.STAIRS, RiskLevel.WARNING)
POLE = alert_for(ObjectClass.POLE, RiskLevel.WARNING)
CROSSWALK = alert_for(ObjectClass.CROSSWALK, RiskLevel.INFORMATION)
URGENT_CAR = alert_for(ObjectClass.CAR, RiskLevel.URGENT)


@pytest.fixture
def subtitles() -> Subtitles:
    return Subtitles(duration_ms=2000, words=DistanceWords.NONE)


def play(subtitles: Subtitles, alerts: dict[int, Alert], times_ms: list[int]) -> list[str | None]:
    return [
        subtitles.text_for(frame_result(alert=alerts.get(time_ms), at_ms=time_ms))
        for time_ms in times_ms
    ]


def test_a_phrase_stays_for_its_duration(subtitles: Subtitles) -> None:
    texts = play(subtitles, {100: STAIRS}, [0, 100, 2000, 2100])

    assert texts == [None, "Escalier devant", "Escalier devant", None]


def test_an_urgent_alert_interrupts(subtitles: Subtitles) -> None:
    texts = play(subtitles, {0: STAIRS, 100: URGENT_CAR}, [0, 100])

    assert texts == ["Escalier devant", "Stop. Voiture devant"]


def test_a_warning_waits_for_the_end_of_the_phrase(subtitles: Subtitles) -> None:
    texts = play(subtitles, {0: URGENT_CAR, 100: STAIRS}, [0, 100, 1900, 2000])

    assert texts == ["Stop. Voiture devant"] * 3 + ["Escalier devant"]


def test_information_is_dropped_when_something_is_shown(subtitles: Subtitles) -> None:
    texts = play(subtitles, {0: STAIRS, 100: CROSSWALK}, [0, 100, 2000])

    assert texts == ["Escalier devant", "Escalier devant", None]


def test_only_the_newest_warning_waits(subtitles: Subtitles) -> None:
    texts = play(subtitles, {0: URGENT_CAR, 100: STAIRS, 200: POLE}, [0, 100, 200, 2000, 4000])

    assert texts[3:] == ["Poteau devant", None]
