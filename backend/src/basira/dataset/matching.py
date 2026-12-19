"""Compares the boxes of a model with the labels, to find the photos where it fails most."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class LabelBox:
    """Corners as shares of the photo."""

    class_index: int
    x_min: float
    y_min: float
    x_max: float
    y_max: float


def read_label_file(path: Path) -> list[LabelBox]:
    """Read a label file that `check_dataset` already accepted."""
    boxes = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        class_value, x, y, width, height = (float(part) for part in line.split())
        boxes.append(
            LabelBox(int(class_value), x - width / 2, y - height / 2, x + width / 2, y + height / 2)
        )
    return boxes


def overlap(first: LabelBox, second: LabelBox) -> float:
    """Intersection over union: 0 when apart, 1 when the same."""
    width = min(first.x_max, second.x_max) - max(first.x_min, second.x_min)
    height = min(first.y_max, second.y_max) - max(first.y_min, second.y_min)
    shared = max(width, 0.0) * max(height, 0.0)
    union = _area(first) + _area(second) - shared
    return shared / union if union > 0 else 0.0


def count_errors(
    truth: Sequence[LabelBox], found: Sequence[LabelBox], *, min_overlap: float
) -> tuple[int, int]:
    """Return (missed objects, invented objects). Each answer can match one object only."""
    pairs = sorted(
        (
            (overlap(real, answer), real_index, answer_index)
            for real_index, real in enumerate(truth)
            for answer_index, answer in enumerate(found)
            if real.class_index == answer.class_index
        ),
        reverse=True,
    )
    matched_truth: set[int] = set()
    matched_found: set[int] = set()
    for score, real_index, answer_index in pairs:
        if score < min_overlap:
            break
        if real_index in matched_truth or answer_index in matched_found:
            continue
        matched_truth.add(real_index)
        matched_found.add(answer_index)
    return len(truth) - len(matched_truth), len(found) - len(matched_found)


def _area(box: LabelBox) -> float:
    return max(box.x_max - box.x_min, 0.0) * max(box.y_max - box.y_min, 0.0)
