"""Makes the HTTPS certificate that lets one phone trust this laptop, at one address.

The phone installs a small authority made only for this. Its private key signs one certificate and
is then forgotten: it is never written, so nobody can later make another certificate that the phone
would trust. The cost is that a new laptop address needs a new certificate on the phone.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from ipaddress import ip_address
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from basira.application.errors import UserError

VALID_FOR = timedelta(days=90)
# The clock of the phone may be a little late.
_CLOCK_MARGIN = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class CertificateFiles:
    certificate: Path
    key: Path
    for_phone: Path
    """The only file to copy to the phone. It holds no secret."""


def _files(folder: Path) -> CertificateFiles:
    return CertificateFiles(
        certificate=folder / "laptop.pem",
        key=folder / "laptop-key.pem",
        for_phone=folder / "basira-phone.crt",
    )


def create_certificate(folder: Path, address: str, *, now: datetime) -> CertificateFiles:
    """Write a new certificate for this address. It replaces the one in the folder."""
    authority_key = ec.generate_private_key(ec.SECP256R1())
    authority_name = _name(f"Basira prototype {address}")
    authority = (
        _certificate(authority_name, authority_name, authority_key.public_key(), now)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(_key_usage(signs_certificates=True), critical=True)
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(authority_key.public_key()), critical=False
        )
        .sign(authority_key, hashes.SHA256())
    )

    key = ec.generate_private_key(ec.SECP256R1())
    certificate = (
        _certificate(_name("Basira laptop"), authority_name, key.public_key(), now)
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ip_address(address))]), critical=False
        )
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(_key_usage(signs_certificates=False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(authority_key.public_key()),
            critical=False,
        )
        .sign(authority_key, hashes.SHA256())
    )

    folder.mkdir(parents=True, exist_ok=True)
    files = _files(folder)
    pem = serialization.Encoding.PEM
    files.for_phone.write_bytes(authority.public_bytes(pem))
    files.certificate.write_bytes(certificate.public_bytes(pem))
    files.key.write_bytes(
        key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    return files


def find_certificate(
    folder: Path, address: str, *, now: datetime, command: str = "basira certificate"
) -> CertificateFiles:
    """Return the certificate of this laptop, or explain why it cannot be used."""
    files = _files(folder)
    advice = f"run `{command}`, then install the new file on the phone"
    if not all(path.is_file() for path in (files.certificate, files.key, files.for_phone)):
        raise UserError(f"no certificate for the phone yet: {advice}")
    certificate = x509.load_pem_x509_certificate(files.certificate.read_bytes())
    names = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    if ip_address(address) not in names.get_values_for_type(x509.IPAddress):
        raise UserError(f"the address of this laptop is now {address}: {advice}")
    if now >= certificate.not_valid_after_utc:
        raise UserError(f"the certificate expired: {advice}")
    return files


def _name(text: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, text)])


def _certificate(
    subject: x509.Name, issuer: x509.Name, public_key: ec.EllipticCurvePublicKey, now: datetime
) -> x509.CertificateBuilder:
    return (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(public_key)
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - _CLOCK_MARGIN)
        .not_valid_after(now + VALID_FOR)
    )


def _key_usage(*, signs_certificates: bool) -> x509.KeyUsage:
    return x509.KeyUsage(
        digital_signature=not signs_certificates,
        content_commitment=False,
        key_encipherment=False,
        data_encipherment=False,
        key_agreement=False,
        key_cert_sign=signs_certificates,
        crl_sign=False,
        encipher_only=False,
        decipher_only=False,
    )
