"""The pairing code of the phone, kept on the laptop so the phone is scanned only once.

It is a secret: whoever has it, on the same Wi-Fi, can connect. It stays in the folder of the
certificate, which Git ignores, and it is never logged.
"""

import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from basira.application.errors import UserError

_CODE_BYTES = 32
# What `secrets.token_urlsafe(32)` writes. The phone checks the same shape.
_CODE = re.compile(r"[A-Za-z0-9_-]{43}")


@dataclass(frozen=True, slots=True)
class Pairing:
    code: str = field(repr=False)
    is_new: bool
    """No phone knows this code yet: it must be scanned."""


def _file(folder: Path) -> Path:
    return folder / "pairing-code.txt"


def new_code() -> str:
    return secrets.token_urlsafe(_CODE_BYTES)


def load_pairing_code(folder: Path) -> Pairing:
    """Return the code the phone already knows, or make the first one."""
    file = _file(folder)
    if not file.is_file():
        code = new_code()
        folder.mkdir(parents=True, exist_ok=True)
        file.write_text(code, encoding="ascii")
        return Pairing(code=code, is_new=True)
    code = file.read_text(encoding="ascii", errors="replace")
    if _CODE.fullmatch(code) is None:
        # Never used as it is: an empty or short code would let anybody in.
        raise UserError("the pairing code is damaged: run `basira forget-phone`, then scan again")
    return Pairing(code=code, is_new=False)


def forget_pairing_code(folder: Path) -> bool:
    """Delete the code. The next start makes another one, which must be scanned."""
    file = _file(folder)
    if not file.is_file():
        return False
    file.unlink()
    return True
