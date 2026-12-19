"""The parts of training that are pure logic: comparing boxes and writing the file lists."""

from pathlib import Path

import pytest
import yaml

from basira.dataset.matching import LabelBox, count_errors, read_label_file
from basira.dataset.prepare import SecondTestRunError, mark_test_set_used, write_lists
from basira.dataset.split import Split, load_split, save_split


def box(class_index: int, x_min: float, x_max: float = 0.0) -> LabelBox:
    return LabelBox(class_index, x_min, 0.2, x_max or x_min + 0.2, 0.6)


class TestCountErrors:
    def test_a_perfect_answer_has_no_error(self) -> None:
        assert count_errors([box(2, 0.1)], [box(2, 0.1)], min_overlap=0.5) == (0, 0)

    def test_a_missed_object_and_an_invented_one(self) -> None:
        missed, invented = count_errors([box(2, 0.1)], [box(2, 0.7)], min_overlap=0.5)

        assert (missed, invented) == (1, 1)

    def test_the_right_place_with_the_wrong_class_is_two_errors(self) -> None:
        """A pole called stairs still leaves the pole unannounced."""
        assert count_errors([box(2, 0.1)], [box(1, 0.1)], min_overlap=0.5) == (1, 1)

    def test_one_answer_cannot_count_for_two_objects(self) -> None:
        truth = [box(2, 0.1), box(2, 0.12)]

        assert count_errors(truth, [box(2, 0.11)], min_overlap=0.5) == (1, 0)

    def test_a_small_overlap_is_not_enough(self) -> None:
        assert count_errors([box(2, 0.1)], [box(2, 0.25)], min_overlap=0.5) == (1, 1)


def test_read_label_file_turns_centers_into_corners(tmp_path: Path) -> None:
    path = tmp_path / "a.txt"
    path.write_text("2 0.5 0.5 0.2 0.4\n\n", encoding="utf-8")

    [found] = read_label_file(path)

    assert found == LabelBox(2, pytest.approx(0.4), pytest.approx(0.3), 0.6, 0.7)  # type: ignore[arg-type]


def test_the_split_file_can_be_read_back(tmp_path: Path) -> None:
    split = Split(train=["medina", "agdal"], val=["gueliz"], test=["hivernage"])

    save_split(tmp_path / "split.yaml", split)

    assert load_split(tmp_path / "split.yaml") == split


def test_the_lists_name_every_photo_of_each_split(tmp_path: Path) -> None:
    photos = {
        "train": [tmp_path / "medina" / "images" / "a.jpg"],
        "val": [tmp_path / "gueliz" / "images" / "b.jpg"],
        "test": [tmp_path / "hivernage" / "images" / "c.jpg"],
    }

    data_file = write_lists(tmp_path / "prepared", photos, ["crosswalk", "stairs", "pole"])

    data = yaml.safe_load(data_file.read_text(encoding="utf-8"))
    assert data["names"] == {0: "crosswalk", 1: "stairs", 2: "pole"}
    test_list = Path(data["test"]).read_text(encoding="utf-8").split()
    assert test_list == [str(photos["test"][0].resolve())]


def test_the_test_set_can_be_used_only_once(tmp_path: Path) -> None:
    """Choosing a model after looking at test scores makes those scores too good."""
    marker = tmp_path / "test-set-used.txt"

    mark_test_set_used(marker, "model sha256 abc")

    with pytest.raises(SecondTestRunError, match="abc"):
        mark_test_set_used(marker, "model sha256 def")
