"""The code that lets one phone connect again without a new scan."""

from pathlib import Path

import pytest

from basira.application.errors import UserError
from basira.infrastructure.web.pairing import forget_pairing_code, load_pairing_code


def test_the_first_code_is_new_and_the_next_ones_are_the_same(tmp_path: Path) -> None:
    folder = tmp_path / "certificates"

    first = load_pairing_code(folder)
    second = load_pairing_code(folder)

    assert first.is_new
    assert not second.is_new, "the phone already knows it"
    assert second.code == first.code
    assert len(first.code) >= 40, "about 256 random bits"


def test_forgetting_the_phone_changes_the_code(tmp_path: Path) -> None:
    before = load_pairing_code(tmp_path)

    assert forget_pairing_code(tmp_path)

    after = load_pairing_code(tmp_path)
    assert after.is_new
    assert after.code != before.code


def test_forgetting_without_a_code_changes_nothing(tmp_path: Path) -> None:
    assert not forget_pairing_code(tmp_path)


@pytest.mark.parametrize("text", ["", "short", "A" * 40 + " B", "é" * 43])
def test_a_damaged_code_is_refused(tmp_path: Path, text: str) -> None:
    """An empty or short code would let anybody in."""
    load_pairing_code(tmp_path)
    [file] = tmp_path.iterdir()
    file.write_text(text, encoding="utf-8")

    with pytest.raises(UserError, match="basira forget-phone"):
        load_pairing_code(tmp_path)


def test_the_code_is_hidden_when_the_object_is_printed(tmp_path: Path) -> None:
    pairing = load_pairing_code(tmp_path)

    assert pairing.code not in repr(pairing)
