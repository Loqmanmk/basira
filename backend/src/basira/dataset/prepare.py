"""Writes the files that tell Ultralytics which photos belong to which split."""

from collections.abc import Mapping, Sequence
from pathlib import Path

import yaml


class SecondTestRunError(Exception):
    """The test set was already used, so its scores would no longer be honest."""


def write_lists(folder: Path, photos: Mapping[str, Sequence[Path]], classes: Sequence[str]) -> Path:
    """Write one list of photos per split, and the data file that names them."""
    folder.mkdir(parents=True, exist_ok=True)
    data: dict[str, object] = {"names": dict(enumerate(classes))}
    for split_name, split_photos in photos.items():
        list_file = folder / f"{split_name}.txt"
        list_file.write_text(
            "".join(f"{photo.resolve()}\n" for photo in split_photos), encoding="utf-8"
        )
        data[split_name] = str(list_file.resolve())
    data_file = folder / "data.yaml"
    data_file.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return data_file


def mark_test_set_used(marker: Path, model: str) -> None:
    """Record the only use of the test set. Refuse a second one."""
    if marker.exists():
        raise SecondTestRunError(
            f"the test set was already used: {marker.read_text(encoding='utf-8').strip()}. "
            "Collect new test photos from new places to test again."
        )
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(f"{model}\n", encoding="utf-8")
