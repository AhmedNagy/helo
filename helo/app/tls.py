"""Helo's own certificates, so that phones in the home Wi-Fi reach it encrypted and without anything outside (D59, rule 11).

Helo makes a certificate authority once. Each phone installs it once. The authority may only vouch for local names
(*.local, localhost) and private addresses: even if its key were stolen, it could not impersonate any website on the
internet. With it Helo signs a certificate for this computer's names, and makes a new one when an address changes or
the old one has a month left.
"""

from __future__ import annotations

import datetime as dt
import ipaddress
import os
import socket
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

PRIVATE = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")]
SERVER_DAYS = 397  # Apple's limit for certificates of a server
RENEW_DAYS = 30


def local_name() -> str:
    """This computer's name in the home network, such as your-mac.local. macOS announces it by itself (Bonjour)."""
    if sys.platform == "darwin":
        try:
            name = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True, timeout=5).stdout.strip()
            if name:
                return f"{name.lower()}.local"
        except (OSError, subprocess.TimeoutExpired):
            pass
    return f"{socket.gethostname().split('.')[0].lower()}.local"


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def _write(path: Path, data: bytes, secret: bool = False) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600 if secret else 0o644)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    tmp.replace(path)


@dataclass(frozen=True)
class Files:
    ca: Path
    certificate: Path
    key: Path
    fingerprint: str  # of the authority, to compare on the phone


class Certificates:
    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.ca_key, self.ca_crt = folder / "helo-ca.key", folder / "helo-ca.crt"
        self.key, self.crt = folder / "server.key", folder / "server.crt"

    def ensure(self, names: list[str], addresses: list[str]) -> Files:
        """The authority, made once, and a server certificate for exactly these names and addresses."""
        ca_key, ca = self._authority()
        wanted = self._names(names, addresses)
        if not self._current(wanted, ca):
            key = ec.generate_private_key(ec.SECP256R1())
            now = _now()
            cert = (x509.CertificateBuilder()
                    .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0] if names else "Helo")]))
                    .issuer_name(ca.subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
                    .not_valid_before(now - dt.timedelta(minutes=5)).not_valid_after(now + dt.timedelta(days=SERVER_DAYS))
                    .add_extension(x509.SubjectAlternativeName(wanted), critical=False)
                    .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                    .add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=False, content_commitment=False, data_encipherment=False,
                                                 key_agreement=True, key_cert_sign=False, crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
                    .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                    .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
                    .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
                    .sign(ca_key, hashes.SHA256()))
            _write(self.key, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()), secret=True)
            _write(self.crt, cert.public_bytes(serialization.Encoding.PEM) + ca.public_bytes(serialization.Encoding.PEM))
        return Files(self.ca_crt, self.crt, self.key, fingerprint(ca))

    def ca_der(self) -> bytes:
        return x509.load_pem_x509_certificate(self.ca_crt.read_bytes()).public_bytes(serialization.Encoding.DER)

    @staticmethod
    def _names(names: list[str], addresses: list[str]) -> list[x509.GeneralName]:
        out: list[x509.GeneralName] = [x509.DNSName(n.lower()) for n in dict.fromkeys(names)]
        for a in dict.fromkeys(addresses):
            ip = ipaddress.ip_address(a)
            if not any(ip in net for net in PRIVATE):
                raise ValueError(f"{a} is not an address in a home network. Helo's certificates are for home networks only.")
            out.append(x509.IPAddress(ip))
        return out

    def _current(self, wanted: list[x509.GeneralName], ca: x509.Certificate) -> bool:
        if not (self.crt.exists() and self.key.exists()):
            return False
        cert = x509.load_pem_x509_certificate(self.crt.read_bytes())
        has = list(cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value)
        return (cert.issuer == ca.subject and set(map(repr, has)) == set(map(repr, wanted))
                and cert.not_valid_after_utc - _now() > dt.timedelta(days=RENEW_DAYS))

    def _authority(self) -> tuple[ec.EllipticCurvePrivateKey, x509.Certificate]:
        if self.ca_key.exists() and self.ca_crt.exists():
            key = serialization.load_pem_private_key(self.ca_key.read_bytes(), None)
            assert isinstance(key, ec.EllipticCurvePrivateKey)
            return key, x509.load_pem_x509_certificate(self.ca_crt.read_bytes())
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"Helo at home ({local_name()})"),
                          x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Helo")])
        now = _now()
        ca = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
              .serial_number(x509.random_serial_number())
              .not_valid_before(now - dt.timedelta(minutes=5)).not_valid_after(now + dt.timedelta(days=3650))
              .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
              .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, key_encipherment=False, content_commitment=False,
                                           data_encipherment=False, key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
              .add_extension(x509.NameConstraints(
                  permitted_subtrees=[x509.DNSName("local"), x509.DNSName("localhost"), *(x509.IPAddress(n) for n in PRIVATE)],
                  excluded_subtrees=None), critical=True)
              .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
              .sign(key, hashes.SHA256()))
        _write(self.ca_key, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()), secret=True)
        _write(self.ca_crt, ca.public_bytes(serialization.Encoding.PEM))
        return key, ca


def fingerprint(cert: x509.Certificate) -> str:
    raw = cert.fingerprint(hashes.SHA256()).hex().upper()
    return " ".join(raw[i:i + 4] for i in range(0, 32, 4))  # the first half is enough to compare by eye
