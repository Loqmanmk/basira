"""Checks of a labelled dataset, before any training. Each mistake here becomes a model mistake."""

from pathlib import Path

import cv2
import numpy as np
import pytest

from basira.application.ports import Image
from basira.dataset.check import check_dataset
from basira.dataset.duplicates import difference_hash, hamming_distance
from basira.dataset.split import Split, propose_split

CLASSES = ("crosswalk", "stairs", "pole")


def photo(seed: int, size: tuple[int, int] = (48, 64)) -> Image:
    """A random photo: two different seeds give two very different images."""
    small = np.random.default_rng(seed).integers(0, 256, (6, 8, 3), dtype=np.uint8)
    return np.asarray(cv2.resize(small, (size[1], size[0]), interpolation=cv2.INTER_NEAREST))


def add_photo(
    root: Path, place: str, name: str, labels: str = "", *, seed: int | None = None
) -> Path:
    folder = root / place
    (folder / "images").mkdir(parents=True, exist_ok=True)
    (folder / "labels").mkdir(parents=True, exist_ok=True)
    (folder / "classes.txt").write_text("\n".join(CLASSES) + "\n", encoding="utf-8")
    image_path = folder / "images" / f"{name}.jpg"
    cv2.imwrite(str(image_path), photo(hash((place, name)) % 10_000 if seed is None else seed))
    (folder / "labels" / f"{name}.txt").write_text(labels, encoding="utf-8")
    return image_path


POLE = "2 0.5 0.5 0.1 0.6\n"
STAIRS = "1 0.5 0.7 0.8 0.3\n"


def split_of(**places: list[str]) -> Split:
    return Split(
        train=places.get("train", []), val=places.get("val", []), test=places.get("test", [])
    )


@pytest.fixture
def root(tmp_path: Path) -> Path:
    for place, split in (("medina", "a"), ("gueliz", "b"), ("hivernage", "c")):
        for index in range(3):
            add_photo(tmp_path, place, f"{split}{index}", POLE)
    return tmp_path


SPLIT = split_of(train=["medina"], val=["gueliz"], test=["hivernage"])


def problems(root: Path, split: Split = SPLIT) -> list[str]:
    return check_dataset(root, CLASSES, split, max_duplicate_bits=6).problems


class TestLabels:
    def test_a_clean_dataset_has_no_problem(self, root: Path) -> None:
        assert problems(root) == []

    def test_counts_boxes_per_class_and_split(self, root: Path) -> None:
        add_photo(root, "medina", "x", POLE + STAIRS)

        report = check_dataset(root, CLASSES, SPLIT, max_duplicate_bits=6)

        assert report.boxes["train"] == {"crosswalk": 0, "stairs": 1, "pole": 4}
        assert report.images == {"train": 4, "val": 3, "test": 3}

    @pytest.mark.parametrize(
        ("labels", "message"),
        [
            ("3 0.5 0.5 0.1 0.1\n", "class 3"),
            ("2 0.5 0.5 0.1\n", "5 numbers"),
            ("2 0.5 0.5 abc 0.1\n", "5 numbers"),
            ("2 1.5 0.5 0.1 0.1\n", "outside the image"),
            ("2 0.5 0.5 0.0 0.1\n", "empty box"),
            ("2 0.95 0.5 0.2 0.1\n", "outside the image"),
        ],
    )
    def test_a_wrong_line_is_reported_with_its_place(
        self, root: Path, labels: str, message: str
    ) -> None:
        add_photo(root, "medina", "bad", labels)

        [problem] = problems(root)

        assert "bad.txt line 1" in problem
        assert message in problem

    def test_a_photo_without_a_label_file_is_reported(self, root: Path) -> None:
        """An empty file means "nothing here". A missing file means "forgotten"."""
        add_photo(root, "medina", "forgotten", POLE)
        (root / "medina" / "labels" / "forgotten.txt").unlink()

        assert any("forgotten.jpg has no label file" in problem for problem in problems(root))

    def test_a_label_without_a_photo_is_reported(self, root: Path) -> None:
        (root / "medina" / "labels" / "lost.txt").write_text(POLE, encoding="utf-8")

        assert any("lost.txt has no photo" in problem for problem in problems(root))

    def test_classes_in_another_order_are_refused(self, root: Path) -> None:
        """Label Studio numbers the classes in the order of its settings."""
        (root / "gueliz" / "classes.txt").write_text("pole\nstairs\ncrosswalk\n", encoding="utf-8")

        assert any("gueliz" in problem and "classes.txt" in problem for problem in problems(root))

    def test_a_photo_that_cannot_be_read_is_reported(self, root: Path) -> None:
        path = add_photo(root, "medina", "broken", POLE)
        path.write_bytes(b"not a photo")

        assert any("broken.jpg cannot be read" in problem for problem in problems(root))


class TestSplit:
    def test_every_place_must_be_in_exactly_one_split(self, root: Path) -> None:
        split = split_of(train=["medina", "gueliz"], val=["gueliz"], test=["hivernage"])

        assert any(
            "gueliz" in problem and "two splits" in problem for problem in problems(root, split)
        )

    def test_a_forgotten_place_is_reported(self, root: Path) -> None:
        split = split_of(train=["medina"], val=["gueliz"])

        assert any(
            "hivernage" in problem and "no split" in problem for problem in problems(root, split)
        )

    def test_a_split_cannot_name_a_missing_place(self, root: Path) -> None:
        split = split_of(train=["medina", "agdal"], val=["gueliz"], test=["hivernage"])

        assert any("agdal" in problem for problem in problems(root, split))

    def test_an_empty_split_is_reported(self, root: Path) -> None:
        split = split_of(train=["medina", "gueliz", "hivernage"])

        assert any("test" in problem and "empty" in problem for problem in problems(root, split))

    def test_the_proposal_puts_whole_places_in_each_split(self) -> None:
        sizes = {f"place-{index}": 50 + index for index in range(10)}

        split = propose_split(sizes)

        named = split.train + split.val + split.test
        assert sorted(named) == sorted(sizes)
        assert split.val
        assert split.test
        train_images = sum(sizes[place] for place in split.train)
        # The target is 70% of the photos for training.
        assert train_images / sum(sizes.values()) == pytest.approx(0.7, abs=0.05)

    @pytest.mark.parametrize("count", [3, 4, 5])
    def test_few_places_still_fill_every_split(self, count: int) -> None:
        sizes = {f"place-{index}": 10 for index in range(count)}

        split = propose_split(sizes)

        assert split.train
        assert split.val
        assert split.test

    def test_the_proposal_is_the_same_every_time(self) -> None:
        sizes = {f"place-{index}": 40 for index in range(7)}

        assert propose_split(sizes) == propose_split(dict(reversed(sizes.items())))

    def test_three_places_are_needed(self) -> None:
        with pytest.raises(ValueError, match="three places"):
            propose_split({"a": 10, "b": 10})


class TestDuplicates:
    def test_a_photo_and_its_smaller_copy_have_almost_the_same_hash(self) -> None:
        image = photo(1, (480, 640))
        smaller = np.asarray(cv2.resize(image, (320, 240)), dtype=np.uint8)

        assert hamming_distance(difference_hash(image), difference_hash(smaller)) <= 6

    def test_a_brighter_copy_has_almost_the_same_hash(self) -> None:
        """Phones change the exposure from one photo to the next."""
        image = photo(1, (480, 640))
        brighter = np.clip(image.astype(np.int16) + 60, 0, 255).astype(np.uint8)

        assert hamming_distance(difference_hash(image), difference_hash(brighter)) <= 6

    def test_two_different_photos_have_different_hashes(self) -> None:
        assert hamming_distance(difference_hash(photo(1)), difference_hash(photo(2))) > 6

    def test_the_same_photo_in_train_and_test_is_reported(self, root: Path) -> None:
        """Near-identical photos in train and test give scores that are too good."""
        add_photo(root, "medina", "street", POLE, seed=777)
        add_photo(root, "hivernage", "street-again", POLE, seed=777)

        found = [problem for problem in problems(root) if "almost identical" in problem]

        assert len(found) == 1
        assert "street.jpg" in found[0]
        assert "street-again.jpg" in found[0]

    def test_the_same_photo_twice_in_train_is_allowed(self, root: Path) -> None:
        add_photo(root, "medina", "one", POLE, seed=777)
        add_photo(root, "medina", "two", POLE, seed=777)

        assert problems(root) == []
