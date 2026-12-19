"""Puts whole places in train, val or test, so the test shows streets the model never saw."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import yaml

_TARGET_SHARES = {"train": 0.7, "val": 0.15, "test": 0.15}
_MIN_PLACES = 3


@dataclass(frozen=True, slots=True)
class Split:
    train: list[str]
    val: list[str]
    test: list[str]

    def as_dict(self) -> dict[str, list[str]]:
        return {"train": self.train, "val": self.val, "test": self.test}


def propose_split(images_per_place: Mapping[str, int]) -> Split:
    """Give each other place, largest first, to the split that misses the most images.

    Photos from one place look alike, so a place is never cut in two.
    """
    if len(images_per_place) < _MIN_PLACES:
        raise ValueError("a split needs at least three places")
    total = sum(images_per_place.values())
    by_size = sorted(images_per_place.items(), key=lambda item: (-item[1], item[0]))
    # The two smallest places go to val and test first, so neither split stays empty.
    chosen: dict[str, list[str]] = {"train": [], "val": [by_size[-1][0]], "test": [by_size[-2][0]]}
    images = {"train": 0, "val": by_size[-1][1], "test": by_size[-2][1]}
    for place, count in by_size[:-2]:
        name = min(
            _TARGET_SHARES,
            key=lambda split: (
                images[split] - _TARGET_SHARES[split] * total,
                -_TARGET_SHARES[split],
            ),
        )
        chosen[name].append(place)
        images[name] += count
    return Split(
        train=sorted(chosen["train"]), val=sorted(chosen["val"]), test=sorted(chosen["test"])
    )


def load_split(path: Path) -> Split:
    content = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return Split(
        train=list(content.get("train") or []),
        val=list(content.get("val") or []),
        test=list(content.get("test") or []),
    )


def save_split(path: Path, split: Split) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as file:
        file.write("# Each place goes in one split only. Edit freely, then check again.\n")
        yaml.safe_dump(split.as_dict(), file, sort_keys=False)
