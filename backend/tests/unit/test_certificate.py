"""The phone trusts one laptop address for a short time, and nothing else."""

from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.x509.verification import PolicyBuilder, Store, VerificationError

from basira.application.errors import UserError
from basira.infrastructure.web.certificate import create_certificate, find_certificate

ADDRESS = "192.168.1.20"
NOW = datetime(2026, 12, 23, 12, tzinfo=UTC)


def load(path: Path) -> x509.Certificate:
    return x509.load_pem_x509_certificate(path.read_bytes())


def verify(folder: Path, address: str, at: datetime) -> None:
    files = find_certificate(folder, ADDRESS, now=NOW)
    verifier = (
        PolicyBuilder()
        .store(Store([load(files.for_phone)]))
        .time(at)
        .build_server_verifier(x509.IPAddress(ip_address(address)))
    )
    verifier.verify(load(files.certificate), [])


def test_the_phone_trusts_the_laptop_at_its_address(tmp_path: Path) -> None:
    create_certificate(tmp_path, ADDRESS, now=NOW)

    verify(tmp_path, ADDRESS, at=NOW)


def test_another_address_is_not_trusted(tmp_path: Path) -> None:
    create_certificate(tmp_path, ADDRESS, now=NOW)

    with pytest.raises(VerificationError):
        verify(tmp_path, "192.168.1.21", at=NOW)


def test_the_trust_ends_by_itself(tmp_path: Path) -> None:
    create_certificate(tmp_path, ADDRESS, now=NOW)

    with pytest.raises(VerificationError):
        verify(tmp_path, ADDRESS, at=NOW + timedelta(days=91))


def test_only_the_server_key_is_written(tmp_path: Path) -> None:
    """Without the key of the authority, nobody can make another certificate the phone trusts."""
    files = create_certificate(tmp_path, ADDRESS, now=NOW)

    keys = [path for path in tmp_path.iterdir() if b"PRIVATE KEY" in path.read_bytes()]
    assert keys == [files.key]
    assert load(files.certificate).public_key() != load(files.for_phone).public_key()


def test_a_missing_certificate_is_explained(tmp_path: Path) -> None:
    with pytest.raises(UserError, match="basira certificate"):
        find_certificate(tmp_path / "nothing", ADDRESS, now=NOW)


def test_a_new_laptop_address_is_explained(tmp_path: Path) -> None:
    create_certificate(tmp_path, ADDRESS, now=NOW)

    with pytest.raises(UserError, match=r"192\.168\.1\.21"):
        find_certificate(tmp_path, "192.168.1.21", now=NOW)


def test_an_expired_certificate_is_explained(tmp_path: Path) -> None:
    create_certificate(tmp_path, ADDRESS, now=NOW)

    with pytest.raises(UserError, match="expired"):
        find_certificate(tmp_path, ADDRESS, now=NOW + timedelta(days=91))
