"""Checks the labelled photos exported by Label Studio, place by place.

Expected layout, one folder per place: `<place>/images/*.jpg`, `<place>/labels/*.txt` and
`<place>/classes.txt`. A label line is `class x_center y_center width height`, as shares of the
photo. An empty label file means "nothing to label here"; a missing one means "forgotten".
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

import cv2
import numpy as np

from basira.dataset.duplicates import difference_hash, hamming_distance
from basira.dataset.split import Split

_PHOTO_TYPES = {".jpg", ".jpeg", ".png"}
_NUMBERS_PER_LINE = 5
# Rounding in the exported files can put an edge a hair outside the photo.
_TOLERANCE = 1e-6


@dataclass
class DatasetReport:
    problems: list[str] = field(default_factory=list)
    images: dict[str, int] = field(default_factory=dict)
    boxes: dict[str, dict[str, int]] = field(default_factory=dict)
    photos: dict[str, list[Path]] = field(default_factory=dict)
    """The photos of each split that have a label file."""


@dataclass(frozen=True, slots=True)
class _Hashed:
    split: str
    photo: Path
    value: int


def check_dataset(
    root: Path, classes: Sequence[str], split: Split, *, max_duplicate_bits: int
) -> DatasetReport:
    report = DatasetReport()
    places = sorted(path.name for path in root.iterdir() if path.is_dir())
    _check_split(places, split, report)
    hashed: list[_Hashed] = []
    for split_name, split_places in split.as_dict().items():
        report.images[split_name] = 0
        report.boxes[split_name] = dict.fromkeys(classes, 0)
        report.photos[split_name] = []
        for place in split_places:
            if place not in places:
                continue
            for photo in _check_place(root / place, classes, split_name, report):
                value = _hash_of(photo, report)
                if value is not None:
                    hashed.append(_Hashed(split_name, photo, value))
    _check_duplicates(hashed, max_duplicate_bits, report)
    return report


def _check_split(places: list[str], split: Split, report: DatasetReport) -> None:
    named = split.train + split.val + split.test
    for place in sorted(set(named)):
        if named.count(place) > 1:
            report.problems.append(f"place {place!r} is in two splits")
        if place not in places:
            report.problems.append(f"place {place!r} is in the split but has no folder")
    for place in places:
        if place not in named:
            report.problems.append(f"place {place!r} is in no split")
    for name, split_places in split.as_dict().items():
        if not split_places:
            report.problems.append(f"the {name} split is empty")


def _check_place(
    folder: Path, classes: Sequence[str], split_name: str, report: DatasetReport
) -> list[Path]:
    """Count the labels of one place and return its photos that have a label file."""
    classes_file = folder / "classes.txt"
    found = classes_file.read_text(encoding="utf-8").split() if classes_file.is_file() else []
    if found != list(classes):
        report.problems.append(
            f"{folder.name}/classes.txt must list {list(classes)} in this order, found {found}"
        )
        return []

    photos = sorted(p for p in (folder / "images").glob("*") if p.suffix.lower() in _PHOTO_TYPES)
    labels = {path.stem: path for path in (folder / "labels").glob("*.txt")}
    for stem in sorted(set(labels) - {photo.stem for photo in photos}):
        report.problems.append(f"{folder.name}/labels/{stem}.txt has no photo")

    labelled = []
    for photo in photos:
        label = labels.get(photo.stem)
        if label is None:
            report.problems.append(f"{folder.name}/images/{photo.name} has no label file")
            continue
        labelled.append(photo)
        report.images[split_name] += 1
        report.photos[split_name].append(photo)
        for class_index in _read_labels(label, len(classes), f"{folder.name}/labels", report):
            report.boxes[split_name][classes[class_index]] += 1
    return labelled


def _read_labels(path: Path, class_count: int, where: str, report: DatasetReport) -> list[int]:
    found = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        problem = _line_problem(line, class_count)
        if problem:
            report.problems.append(f"{where}/{path.name} line {number}: {problem}")
        else:
            found.append(int(float(line.split()[0])))
    return found


def _line_problem(line: str, class_count: int) -> str | None:
    parts = line.split()
    try:
        values = [float(part) for part in parts]
    except ValueError:
        values = []
    if len(parts) != _NUMBERS_PER_LINE or len(values) != _NUMBERS_PER_LINE:
        return "a box needs 5 numbers: class x_center y_center width height"
    class_value, x, y, width, height = values
    if not class_value.is_integer() or not 0 <= class_value < class_count:
        return f"class {class_value:g} does not exist"
    if not all(math.isfinite(value) for value in values) or width <= 0 or height <= 0:
        return "empty box"
    edges = (x - width / 2, y - height / 2, x + width / 2, y + height / 2)
    if any(edge < -_TOLERANCE or edge > 1 + _TOLERANCE for edge in edges):
        return "box outside the image"
    return None


def _hash_of(photo: Path, report: DatasetReport) -> int | None:
    image = cv2.imread(str(photo))
    if image is None:
        report.problems.append(f"{photo.parent.parent.name}/images/{photo.name} cannot be read")
        return None
    return difference_hash(np.asarray(image, dtype=np.uint8))


def _check_duplicates(hashed: list[_Hashed], max_bits: int, report: DatasetReport) -> None:
    for first, second in combinations(hashed, 2):
        if first.split == second.split:
            continue
        if hamming_distance(first.value, second.value) <= max_bits:
            report.problems.append(
                f"almost identical photos in {first.split} and {second.split}: "
                f"{_name(first.photo)} and {_name(second.photo)}"
            )


def _name(photo: Path) -> str:
    return f"{photo.parent.parent.name}/{photo.name}"
