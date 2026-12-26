"""TLS contexts, tried with a handshake between them over the loopback."""

import logging
import socket
import ssl
import threading
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.tls import build_client_context, build_server_context, warn_if_exposed

PEM = serialization.Encoding.PEM


def certificate(
    folder: Path,
    name: str,
    issuer: tuple[x509.Certificate, ec.EllipticCurvePrivateKey] | None = None,
    *,
    password: bytes | None = None,
) -> tuple[x509.Certificate, ec.EllipticCurvePrivateKey]:
    """Write `name.pem` and `name.key`: an authority, or a certificate it issued."""
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.now(UTC)
    signer = key if issuer is None else issuer[1]
    built = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject if issuer is None else issuer[0].subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=issuer is None, path_length=None), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()),
            critical=False,
        )
    )
    if issuer is None:
        built = built.add_extension(
            x509.KeyUsage(
                digital_signature=False,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
    else:
        built = built.add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]),
            critical=False,
        )
    made = built.sign(signer, hashes.SHA256())
    (folder / f"{name}.pem").write_bytes(made.public_bytes(PEM))
    encryption = (
        serialization.BestAvailableEncryption(password)
        if password
        else serialization.NoEncryption()
    )
    (folder / f"{name}.key").write_bytes(
        key.private_bytes(PEM, serialization.PrivateFormat.PKCS8, encryption)
    )
    return made, key


@pytest.fixture(scope="module")
def files(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """An authority with a server and a client certificate, and a stranger's authority."""
    folder = tmp_path_factory.mktemp("tls")
    authority = certificate(folder, "ca")
    certificate(folder, "server", authority)
    certificate(folder, "client", authority)
    stranger = certificate(folder, "other-ca")
    certificate(folder, "stranger", stranger)
    certificate(folder, "locked", authority, password=b"test-only")
    return folder


def at(folder: Path, *names: str) -> list[str]:
    """The paths of files in the folder."""
    return [str(folder / name) for name in names]


def handshake(server: ssl.SSLContext, client: ssl.SSLContext, name: str = "127.0.0.1") -> str:
    """Connect the two and return the protocol, or raise what either side raised."""
    listening = socket.create_server(("127.0.0.1", 0))
    listening.settimeout(5)
    failed: list[Exception] = []

    def serve() -> None:
        try:
            connection, _ = listening.accept()
            connection.settimeout(5)
            with server.wrap_socket(connection, server_side=True) as secured:
                secured.sendall(b"ok")
        except OSError as error:
            failed.append(error)

    thread = threading.Thread(target=serve)
    thread.start()
    try:
        address = listening.getsockname()
        with (
            socket.create_connection(address, timeout=5) as plain,
            client.wrap_socket(plain, server_hostname=name) as secured,
        ):
            assert secured.recv(2) == b"ok"
            version = secured.version()
    finally:
        thread.join(10)
        listening.close()
    if failed:
        raise failed[0]
    return str(version)


def test_a_server_and_a_client_that_checks_it(files: Path) -> None:
    """TLS 1.2 or later."""
    server = build_server_context(*at(files, "server.pem", "server.key"))
    client = build_client_context(*at(files, "ca.pem"))
    assert handshake(server, client) in ("TLSv1.2", "TLSv1.3")
    assert server.minimum_version == client.minimum_version == ssl.TLSVersion.TLSv1_2
    assert client.check_hostname and client.verify_mode == ssl.CERT_REQUIRED


def test_a_client_certificate_can_be_required(files: Path) -> None:
    """One signed by the authority named."""
    server = build_server_context(*at(files, "server.pem", "server.key", "ca.pem"))
    handshake(server, build_client_context(*at(files, "ca.pem", "client.pem", "client.key")))
    for names in (["ca.pem"], ["ca.pem", "stranger.pem", "stranger.key"]):
        with pytest.raises(OSError):
            handshake(server, build_client_context(*at(files, *names)))


def test_a_client_certificate_can_be_optional(files: Path) -> None:
    """Checked when it is sent."""
    server = build_server_context(
        *at(files, "server.pem", "server.key", "ca.pem"), require_client_cert=False
    )
    handshake(server, build_client_context(*at(files, "ca.pem")))


@pytest.mark.parametrize(("authority", "name"), [("other-ca.pem", "127.0.0.1"), ("ca.pem", "x")])
def test_a_server_that_does_not_check_out(files: Path, authority: str, name: str) -> None:
    """Signed by a stranger, or for another name."""
    server = build_server_context(*at(files, "server.pem", "server.key"))
    with pytest.raises(OSError):
        handshake(server, build_client_context(*at(files, authority)), name)


def test_not_checking_is_said_out_loud(files: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Anyone's certificate is accepted."""
    server = build_server_context(*at(files, "stranger.pem", "stranger.key"))
    with caplog.at_level(logging.WARNING):
        handshake(server, build_client_context(verify=False))
    assert "not checked" in caplog.text


@pytest.mark.parametrize(
    ("certfile", "keyfile", "cafile"),
    [
        ("none.pem", "server.key", ""),
        ("server.pem", "client.key", ""),
        ("server.key", "server.pem", ""),
        ("server.pem", "server.key", "server.key"),
        ("locked.pem", "locked.key", ""),
    ],
    ids=["missing", "wrong key", "swapped", "bad authority", "encrypted key"],
)
def test_files_that_cannot_be_loaded(files: Path, certfile: str, keyfile: str, cafile: str) -> None:
    """No file is named, and no password is asked for."""
    cafile = str(files / cafile) if cafile else ""
    for build in (build_server_context, build_client_context):
        arguments = (
            (str(files / certfile), str(files / keyfile), cafile)
            if build is build_server_context
            else (cafile, str(files / certfile), str(files / keyfile))
        )
        with pytest.raises(DicomError, match="can't be loaded") as raised:
            build(*arguments)
        assert str(files) not in str(raised.value)


@pytest.mark.parametrize(
    ("host", "tls_on", "warned"),
    [
        ("0.0.0.0", False, True),
        ("10.1.2.3", False, True),
        ("127.0.0.1", False, False),
        ("localhost", False, False),
        ("0.0.0.0", True, False),
    ],
)
def test_a_warning_when_exposed_without_tls(
    host: str, tls_on: bool, warned: bool, caplog: pytest.LogCaptureFixture
) -> None:
    """Images and names would travel in clear text."""
    with caplog.at_level(logging.WARNING):
        warn_if_exposed(host, tls_on, "the listener")
    assert ("TLS is off" in caplog.text) is warned


def test_an_encrypted_key_is_not_asked_about(files: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A server must not stop at a terminal prompt. Tests have none, so the answer is checked."""
    passwords = []
    real = ssl.SSLContext.load_cert_chain

    def load(context: ssl.SSLContext, *args: object, password: object = None) -> None:
        passwords.append(password)
        real(context, *args, password=password)

    monkeypatch.setattr(ssl.SSLContext, "load_cert_chain", load)
    locked = at(files, "locked.pem", "locked.key")
    with pytest.raises(DicomError):
        build_server_context(*locked)
    with pytest.raises(DicomError):
        build_client_context("", *locked)
    assert [password() for password in passwords] == ["", ""]
