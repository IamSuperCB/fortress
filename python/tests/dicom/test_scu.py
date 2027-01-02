"""The `dicom scu` commands, tried against this package's listener on the loopback."""

import logging
import socket
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydicom.dataset import Dataset
from pydicom.uid import DeflatedExplicitVRLittleEndian, ExplicitVRLittleEndian, RLELossless
from pynetdicom import AE, evt, service_class
from pynetdicom.sop_class import (
    StudyRootQueryRetrieveInformationModelFind,
    StudyRootQueryRetrieveInformationModelGet,
    StudyRootQueryRetrieveInformationModelMove,
    Verification,
)
from typer.testing import CliRunner

from dicom.datasets import SECONDARY_CAPTURE, instance, query, uids
from dicom.network import Receiver, damaged, free_port, written
from dicom.test_tls import certificate
from iamsupercb import config, paths, profiles
from iamsupercb.dicom.connection import ConnectionSettings, Reach, check_connection
from iamsupercb.dicom.errors import DicomError, InvalidValueError
from iamsupercb.dicom.repo import files
from iamsupercb.dicom.repo.factory import LazyArchive, archive_dir
from iamsupercb.dicom.scp import ae_titles
from iamsupercb.dicom.scp.server import ScpListener, start_scp
from iamsupercb.dicom.scp.settings import load_scp_settings
from iamsupercb.dicom.scu import store
from iamsupercb.dicom.scu.association import Remote, resolve_remote
from iamsupercb.dicom.scu.echo import c_echo
from iamsupercb.dicom.scu.find import c_find
from iamsupercb.dicom.scu.get import c_get
from iamsupercb.dicom.scu.move import c_move
from iamsupercb.dicom.scu.settings import ScuSettings, load_scu_settings
from iamsupercb.dicom.scu.store import c_store
from iamsupercb.dicom.transcode import transcode
from iamsupercb.errors import ConfigInvalidError
from solitude.cli import app as solitude


@pytest.fixture(autouse=True)
def app(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """`solitude`, with its log level put back afterwards."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    paths.use_app("solitude")
    monkeypatch.delenv("IAMSUPERCB_PROFILE", raising=False)
    yield
    library.setLevel(before)


class Result:
    """What a command did."""

    def __init__(self, *args: str) -> None:
        result = CliRunner().invoke(solitude, list(args))
        if result.exception and not isinstance(result.exception, SystemExit):
            raise result.exception
        self.code, self.out, self.err = result.exit_code, result.stdout, result.stderr
        # A command leaves the profile it chose chosen; the listener here shares the process.
        paths.use_profile(paths.DEFAULT_PROFILE)


@pytest.fixture
def port() -> int:
    """A free port for a listener that lets this app's SCU call."""
    number = free_port()
    ae_titles.change_settings(port=number, timeout=5)
    ae_titles.add_callers("SOLITUDE", [{"ae_title": "SOLITUDE_SCU"}])
    return number


@pytest.fixture
def listener(port: int) -> Iterator[ScpListener]:
    """A listener serving `SOLITUDE` for the default profile."""
    started = start_scp(load_scp_settings())
    yield started
    started.stop()


@pytest.fixture
def scu(port: int) -> int:
    """The default profile's SCU, pointed at the listener."""
    profiles.create_profile("caller")
    for scope in (None, "caller"):
        config.save_config(
            "dicom_scu",
            {"default_remote_port": port, "default_remote_ae": "SOLITUDE", "timeout": 5},
            scope,
        )
    return port


def archived(profile: str = "default") -> list[str]:
    """What a profile's archive holds."""
    return uids(LazyArchive(archive_dir(profile)).find(query()))


def dicom_file(folder: Path, sop: str = "1.2.3.1.1", **more: Any) -> Path:
    """A synthetic instance in a file."""
    return written(folder, f"{sop}.dcm", files.encode(instance(sop, **more)))


@pytest.mark.parametrize(
    ("app_name", "title"), [("solitude", "SOLITUDE_SCU"), ("multitude", "MULTITUDE_SCU")]
)
def test_the_defaults(app_name: str, title: str) -> None:
    """The documented ones."""
    paths.use_app(app_name)
    found = load_scu_settings()
    assert found.ae_title == title
    assert (found.default_remote_host, found.default_remote_port, found.default_remote_ae) == (
        "localhost",
        104,
        "REMOTE_SCP",
    )
    assert (found.tls, found.tls_verify, found.transfer_syntaxes) == (False, True, [])


def test_the_environment_seeds_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Then the profile's document is the truth."""
    monkeypatch.setenv("IAMSUPERCB_DICOM_SCU_DEFAULT_REMOTE_PORT", "11112")
    assert load_scu_settings().default_remote_port == 11112
    monkeypatch.setenv("IAMSUPERCB_DICOM_SCU_DEFAULT_REMOTE_PORT", "1")
    assert load_scu_settings().default_remote_port == 11112


@pytest.mark.parametrize(
    ("value", "message"),
    [({"tls_keyfile": "key.pem"}, "tls_keyfile needs tls_certfile"), ({"hots": "x"}, "hots")],
)
def test_bad_settings(value: dict[str, str], message: str) -> None:
    """Refused, naming the field."""
    config.save_config("dicom_scu", value)
    with pytest.raises(ConfigInvalidError, match=message):
        load_scu_settings()


@pytest.mark.parametrize(
    "given", [{"ae_title": "A/B"}, {"port": 0}, {"port": 70000}, {"host": " "}]
)
def test_a_remote_that_can_not_be(given: dict[str, Any]) -> None:
    """Refused before anything is dialled."""
    with pytest.raises(InvalidValueError):
        resolve_remote(load_scu_settings(), **given)


def test_echo(listener: ScpListener, scu: int) -> None:
    """A pass."""
    found = Result("dicom", "scu", "echo")
    assert (found.code, found.out) == (0, "[PASS] status=0x0000\n")


def test_echo_where_nothing_listens(scu: int) -> None:
    """It says where it went."""
    found = Result("dicom", "scu", "echo")
    assert (found.code, found.out) == (1, "")
    assert f"[FAIL] no association with SOLITUDE at localhost:{scu}: nothing answered" in found.err
    found = Result("dicom", "scu", "echo", "--host", "no such host")
    assert found.code == 1
    assert "[FAIL] no association with SOLITUDE at no such host" in found.err


@pytest.mark.parametrize(
    ("options", "reason"),
    [
        (["--remote-ae-title", "WRONG"], "Called AE title not recognised"),
        (["--local-ae-title", "STRANGER"], "Calling AE title not recognised"),
    ],
)
def test_a_refusal(listener: ScpListener, scu: int, options: list[str], reason: str) -> None:
    """Said as the remote said it."""
    found = Result("dicom", "scu", "echo", *options)
    assert found.code == 1
    assert f"refused the association: {reason}" in found.err


def test_store(listener: ScpListener, scu: int, tmp_path: Path) -> None:
    """Files and folders, over one association; a bad file doesn't stop the others."""
    folder = tmp_path / "study"
    (folder / "series").mkdir(parents=True)
    dicom_file(folder, "1.2.3.1.1")
    written(folder, "notes.txt", b"not DICOM")
    written(folder, ".hidden", b"not looked at")
    dicom_file(folder / "series", "1.2.3.1.2")
    found = Result("dicom", "scu", "store", str(folder), str(tmp_path / "missing.dcm"))
    assert found.code == 1
    assert found.out == "sent=2 failed=2 total=4\n"
    assert f"[FAIL] {folder / 'notes.txt'}: it can't be read as a DICOM instance" in found.err
    assert f"[FAIL] {tmp_path / 'missing.dcm'}: " in found.err
    assert archived() == ["1.2.3.1.1", "1.2.3.1.2"]


def test_store_reports_what_the_remote_did_not_keep(
    listener: ScpListener, scu: int, tmp_path: Path
) -> None:
    """With the status it gave."""
    ae_titles.change_settings(min_free_mb=10**9)
    listener.apply(load_scp_settings())
    found = Result("dicom", "scu", "store", str(dicom_file(tmp_path)))
    assert (found.code, found.out) == (1, "sent=0 failed=1 total=1\n")
    assert "the remote did not keep it: status 0xA700" in found.err


def test_store_in_the_syntax_asked(listener: ScpListener, scu: int, tmp_path: Path) -> None:
    """Converted on the way."""
    found = Result(
        "dicom", "scu", "store", str(dicom_file(tmp_path)), "--transfer-syntax", "RLELossless"
    )
    assert (found.code, found.out) == (0, "sent=1 failed=0 total=1\n")
    [kept] = archive_dir().rglob("*.dcm")
    assert files.read(kept).file_meta.TransferSyntaxUID == RLELossless


def test_a_syntax_that_is_not_one_is_named(scu: int, tmp_path: Path) -> None:
    """On the command line the value is the user's own."""
    found = Result("dicom", "scu", "store", str(dicom_file(tmp_path)), "--transfer-syntax", "gzip")
    assert found.code != 0
    assert "'gzip' is not a transfer syntax" in found.err


def test_store_of_an_empty_folder(scu: int, tmp_path: Path) -> None:
    """Nothing to do, and nobody is called."""
    (tmp_path / "empty").mkdir()
    found = Result("dicom", "scu", "store", str(tmp_path / "empty"))
    assert (found.code, found.out) == (0, "sent=0 failed=0 total=0\n")


def test_store_from_a_folder_that_can_not_be_read(scu: int, tmp_path: Path) -> None:
    """A failure, not a shorter list."""
    closed = tmp_path / "study" / "closed"
    closed.mkdir(parents=True)
    closed.chmod(0)
    try:
        found = Result("dicom", "scu", "store", str(tmp_path / "study"))
    finally:
        closed.chmod(0o700)
    assert (found.code, found.out) == (1, "")
    assert f"[FAIL] {closed} can't be read: Permission denied" in found.err


def test_store_of_a_path_that_can_not_be_reached(
    listener: ScpListener, scu: int, tmp_path: Path
) -> None:
    """A line for it, and the others are sent."""
    closed = tmp_path / "closed"
    closed.mkdir()
    unreachable = dicom_file(closed, "1.2.3.1.1")
    good = dicom_file(tmp_path, "1.2.3.1.2")
    closed.chmod(0)
    try:
        found = Result("dicom", "scu", "store", str(unreachable), str(good))
    finally:
        closed.chmod(0o700)
    assert (found.code, found.out) == (1, "sent=1 failed=1 total=2\n")
    assert f"[FAIL] {unreachable}: it can't be read as a DICOM instance" in found.err


def test_store_of_a_damaged_file(listener: ScpListener, scu: int, tmp_path: Path) -> None:
    """An element that can't be decoded fails its file, and no other."""
    broken = dicom_file(tmp_path, "1.2.3.1.1")
    broken.write_bytes(damaged(broken.read_bytes(), b"\x08\x00\x16\x00", b"UI"))
    found = Result("dicom", "scu", "store", str(broken), str(dicom_file(tmp_path, "1.2.3.1.2")))
    assert (found.code, found.out) == (1, "sent=1 failed=1 total=2\n")
    assert f"[FAIL] {broken}: it can't be read as a DICOM instance" in found.err
    assert archived() == ["1.2.3.1.2"]


def test_a_dropped_association(tmp_path: Path) -> None:
    """One error, and the rest are not tried."""
    port = free_port()
    entity = AE(ae_title="DROPS")
    entity.add_supported_context(SECONDARY_CAPTURE, [ExplicitVRLittleEndian])

    def drop(event: Any) -> int:
        event.assoc.abort()
        return 0

    server = entity.start_server(
        ("127.0.0.1", port), block=False, evt_handlers=[(evt.EVT_C_STORE, drop)]
    )
    settings = load_scu_settings().model_copy(update={"timeout": 5})
    wanted = [dicom_file(tmp_path, f"1.2.{number}") for number in range(3)]
    done = c_store(settings, resolve_remote(settings, "127.0.0.1", port, "DROPS"), wanted)
    server.shutdown()
    assert (done.sent, done.failed, done.total) == (0, 3, 3)
    assert done.error == "the association was dropped, so the rest were not sent"
    assert len(done.failures) == 1


def test_a_remote_that_accepts_nothing_asked(tmp_path: Path) -> None:
    """Not taken for silence."""
    port = free_port()
    entity = AE(ae_title="ECHO")
    entity.add_supported_context(Verification)
    server = entity.start_server(("127.0.0.1", port), block=False)
    settings = load_scu_settings()
    remote = resolve_remote(settings, "127.0.0.1", port, "ECHO")
    with pytest.raises(DicomError, match="accepts none of what was asked"):
        c_store(settings, remote, [dicom_file(tmp_path)])
    server.shutdown()


def test_store_of_files_that_can_not_be_offered(tmp_path: Path) -> None:
    """One without a usable SOP class, and one in a syntax the settings don't allow: each is
    counted and nobody is called."""
    nameless = instance()
    del nameless.SOPInstanceUID
    nameless.SOPClassUID = ""
    broken = tmp_path / "no-class.dcm"
    nameless.file_meta.MediaStorageSOPClassUID = SECONDARY_CAPTURE
    nameless.file_meta.MediaStorageSOPInstanceUID = "1.2.3"
    nameless.save_as(broken, enforce_file_format=True)
    packed = instance("1.2.9")
    transcode(packed, RLELossless)
    compressed = written(tmp_path, "packed.dcm", files.encode(packed))
    settings = load_scu_settings().model_copy(
        update={"transfer_syntaxes": ["1.2.840.10008.1.2.4.50"]}
    )
    remote = resolve_remote(settings, "127.0.0.1", free_port(), "NOBODY")
    done = c_store(settings, remote, [broken, compressed])
    assert (done.sent, done.failed, done.error) == (0, 2, None)
    assert [reason for _, reason in done.failures] == [
        "it can't be read as a DICOM instance",
        "its transfer syntax is not allowed",
    ]


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (DicomError("it can't be converted"), "it can't be converted"),
        (RuntimeError("SECRET"), "it could not be sent (RuntimeError)"),
    ],
)
def test_store_of_a_file_that_fails_on_the_way(
    listener: ScpListener,
    scu: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    reason: str,
) -> None:
    """The next one is still sent."""
    real = store.convert_for_peer

    def fail_first(dataset: Any, accepted: Any) -> None:
        if dataset.SOPInstanceUID == "1.2.1":
            raise error
        real(dataset, accepted)

    monkeypatch.setattr(store, "convert_for_peer", fail_first)
    wanted = [dicom_file(tmp_path, "1.2.1"), dicom_file(tmp_path, "1.2.2")]
    settings = load_scu_settings()
    done = c_store(settings, resolve_remote(settings), wanted)
    assert (done.sent, done.failed) == (1, 1)
    assert done.failures == [(wanted[0], reason)]


def two_studies(folder: Path, scu: int) -> None:
    """Put two studies in the listener's archive."""
    for sop, study, series in (("1.1.1.1", "1.1", "1.1.1"), ("1.2.1.1", "1.2", "1.2.1")):
        LazyArchive(archive_dir("default")).store(instance(sop, study, series))


def test_find(listener: ScpListener, scu: int, tmp_path: Path) -> None:
    """A line for each match, then how many."""
    two_studies(tmp_path, scu)
    found = Result("dicom", "scu", "find", "--patient-id", "TEST-1")
    assert found.code == 0, found.err
    lines = found.out.splitlines()
    assert lines[-1] == "found=2"
    assert lines[0].startswith("PatientID=TEST-1 PatientName=Test^Patient StudyInstanceUID=1.1 ")
    assert "QueryRetrieveLevel" not in found.out
    found = Result("dicom", "scu", "find", "--query-retrieve-level", "patient")
    assert found.out.splitlines()[-1] == "found=1"
    found = Result("dicom", "scu", "find", "--patient-id", "NOBODY")
    assert (found.code, found.out) == (0, "found=0\n")


def test_find_with_a_value_that_can_not_be_read(scu: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """The rest is shown, and the command says something was left out."""
    real = service_class.encode

    def encode_badly(*args: Any, **kwargs: Any) -> bytes:
        return damaged(real(*args, **kwargs), b"\x10\x00\x10\x00", b"PN")

    def answer(event: Any) -> Iterator[tuple[int, Dataset]]:
        match = Dataset()
        match.QueryRetrieveLevel = "STUDY"
        match.PatientName = "Test^Patient"
        match.StudyInstanceUID = "1.2.3"
        yield 0xFF00, match

    monkeypatch.setattr(service_class, "encode", encode_badly)
    port = free_port()
    entity = AE(ae_title="DAMAGES")
    entity.add_supported_context(StudyRootQueryRetrieveInformationModelFind, ExplicitVRLittleEndian)
    server = entity.start_server(
        ("127.0.0.1", port), block=False, evt_handlers=[(evt.EVT_C_FIND, answer)]
    )
    try:
        found = Result("dicom", "scu", "find", "--port", str(port))
    finally:
        server.shutdown()
    assert (found.code, found.out) == (1, "StudyInstanceUID=1.2.3\nfound=1\n")
    assert "[FAIL] some of what the remote sent can't be read, and is left out" in found.err


@pytest.mark.parametrize("operation", ["find", "get", "move"])
def test_the_query_given_is_left_as_it_was(listener: ScpListener, scu: int, operation: str) -> None:
    """A caller can use it again."""
    settings = load_scu_settings()
    remote = resolve_remote(settings)
    given = query(StudyInstanceUID="9.9")
    if operation == "find":
        c_find(settings, remote, given, "study", "STUDY")
    elif operation == "get":
        c_get(settings, remote, given, "study", "STUDY", LazyArchive(archive_dir("caller")))
    else:
        c_move(settings, remote, given, "study", "STUDY", "DEST")
    assert given == query(StudyInstanceUID="9.9")


def test_find_that_can_not_be(scu: int) -> None:
    """A level its model lacks, or an empty filter, is refused before anything is sent."""
    found = Result(
        "dicom", "scu", "find", "--query-model", "study", "--query-retrieve-level", "PATIENT"
    )
    assert "[FAIL] the study model has no PATIENT level" in found.err
    assert (
        "[FAIL] the PatientID filter is empty"
        in Result("dicom", "scu", "find", "--patient-id", "").err
    )


@pytest.mark.parametrize(
    "command",
    [
        ["find"],
        ["get", "--study-instance-uid", "1.1"],
        ["move", "--study-instance-uid", "1.1", "--destination", "DEST"],
    ],
)
def test_no_answer_is_not_nothing_found(scu: int, command: list[str]) -> None:
    """A failure to ask exits 1 and says why."""
    found = Result("dicom", "scu", *command)
    assert (found.code, found.out) == (1, "")
    assert "[FAIL] no association with SOLITUDE" in found.err


def test_get_into_the_profiles_archive(listener: ScpListener, scu: int, tmp_path: Path) -> None:
    """`-p` chooses whose settings and archive."""
    two_studies(tmp_path, scu)
    found = Result("-p", "caller", "dicom", "scu", "get", "--study-instance-uid", "1.1")
    assert (found.code, found.out) == (0, "completed=1 failed=0 warning=0\n"), found.err
    assert archived("caller") == ["1.1.1.1"]
    assert archived() == ["1.1.1.1", "1.2.1.1"]


def test_get_that_partly_fails(
    listener: ScpListener, scu: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exit 1, with the status first."""
    two_studies(tmp_path, scu)
    profiles.set_profile("caller")
    (archive_dir().parent).mkdir(parents=True)
    written(archive_dir().parent, "archive", b"a file where the archive belongs")
    found = Result("-p", "caller", "dicom", "scu", "get", "--study-instance-uid", "1.1")
    assert (found.code, found.out) == (1, "completed=0 failed=1 warning=0\n")
    assert found.err.splitlines()[-1].startswith("[FAIL] status=0x")


@pytest.mark.parametrize(
    "options",
    [
        [],
        ["--patient-id", "TEST*"],
        ["--study-instance-uid", "1.*"],
        ["--query-retrieve-level", "SERIES", "--study-instance-uid", "1.1"],
    ],
)
def test_get_and_move_must_name_something_exactly(scu: int, options: list[str]) -> None:
    """Said here, not left to the remote."""
    for command in (["get"], ["move", "--destination", "DEST"]):
        found = Result("dicom", "scu", *command, *options)
        assert found.code == 1
        assert "[FAIL] name exactly, without * or ?" in found.err


@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("--patient-name", "Test"),
        ("--modality", "CT"),
        ("--study-date", "20260101"),
        ("--modality", ""),
    ],
)
def test_get_and_move_take_no_filter_a_system_may_ignore(scu: int, option: str, value: str) -> None:
    """It could send the whole study for one kind of it."""
    for command in (["get"], ["move", "--destination", "DEST"]):
        found = Result("dicom", "scu", *command, "--study-instance-uid", "1.1", option, value)
        assert found.code == 1
        assert f"[FAIL] {option} can't narrow a get or move" in found.err
        assert option not in Result("dicom", "scu", command[0], "--help").out


def test_move(listener: ScpListener, scu: int, tmp_path: Path) -> None:
    """To a destination the AE title lists."""
    two_studies(tmp_path, scu)
    receiver = Receiver()
    ae_titles.add_destination("SOLITUDE", receiver.listed())
    listener.apply(load_scp_settings())
    found = Result("dicom", "scu", "move", "--destination", "DEST", "--sop-instance-uid", "1.2.1.1")
    receiver.close()
    assert (found.code, found.out) == (0, "completed=1 failed=0 warning=0\n"), found.err
    assert uids(receiver.arrived) == ["1.2.1.1"]


def test_move_to_an_unknown_destination(listener: ScpListener, scu: int, tmp_path: Path) -> None:
    """Not to be mistaken for a move of nothing."""
    two_studies(tmp_path, scu)
    found = Result(
        "dicom", "scu", "move", "--destination", "NOWHERE", "--study-instance-uid", "1.1"
    )
    assert (found.code, found.out) == (1, "completed=0 failed=0 warning=0\n")
    assert "[FAIL] status=0xA801 the remote does not know that destination" in found.err


def test_tls(port: int, scu: int, tmp_path: Path) -> None:
    """With the certificates of the profile's settings."""
    folder = tmp_path / "tls"
    folder.mkdir()
    authority = certificate(folder, "ca")
    certificate(folder, "server", authority)
    certificate(folder, "client", authority)
    ae_titles.change_settings(
        tls_certfile=str(folder / "server.pem"),
        tls_keyfile=str(folder / "server.key"),
        tls_cafile=str(folder / "ca.pem"),
    )
    listener = start_scp(load_scp_settings())
    settings = config.load_config("dicom_scu")
    assert Result("dicom", "scu", "echo").code == 1  # in the clear
    config.save_config(
        "dicom_scu",
        settings
        | {
            "tls": True,
            "tls_cafile": str(folder / "ca.pem"),
            "tls_certfile": str(folder / "client.pem"),
            "tls_keyfile": str(folder / "client.key"),
        },
    )
    # The settings say `localhost`; this certificate names only the address.
    assert Result("dicom", "scu", "echo").code == 1
    config.save_config(
        "dicom_scu",
        config.load_config("dicom_scu") | {"tls_server_hostname": "127.0.0.1"},
    )
    found = Result("dicom", "scu", "echo")
    config.save_config("dicom_scu", settings | {"tls": True, "tls_cafile": str(folder / "no.pem")})
    broken = Result("dicom", "scu", "echo")
    listener.stop()
    assert (found.code, found.out) == (0, "[PASS] status=0x0000\n"), found.err
    assert "[FAIL] the TLS certificate, key or authority file can't be loaded" in broken.err
    assert str(folder) not in broken.err


def test_settings_with_unset_values_written_as_null(app_root: Path) -> None:
    """As an earlier generation may have written them."""
    unset = (
        "transfer_syntaxes",
        "tls_cafile",
        "tls_certfile",
        "tls_keyfile",
        "tls_server_hostname",
    )
    config.save_config("dicom_scu", dict.fromkeys(unset))
    found = load_scu_settings()
    assert [getattr(found, name) for name in unset] == [[], "", "", "", ""]


def stored_for(sop: str, study: str, **patient: str) -> None:
    """An instance of a patient whose name or ID may need a character set, in the archive."""
    named = instance(sop, study, f"{study}.1", SpecificCharacterSet="ISO_IR 192", **patient)
    LazyArchive(archive_dir("default")).store(named)


@pytest.mark.parametrize("name", ["山田", "Gü"])
def test_a_name_beyond_ascii_is_asked_for_as_typed(
    listener: ScpListener, scu: int, name: str
) -> None:
    """Sent without its character set, it would be `??`, which also matches `Li`."""
    stored_for("1.1.1.1", "1.1", PatientName=name)
    stored_for("1.2.1.1", "1.2", PatientName="Li")
    found = Result("dicom", "scu", "find", "--patient-name", name)
    assert found.code == 0, found.err
    assert found.out.splitlines()[-1] == "found=1"
    assert f"PatientName={name} " in found.out


def test_an_id_beyond_latin_1_fetches_that_patient(listener: ScpListener, scu: int) -> None:
    """Not `ID-?`, which would name more than one."""
    stored_for("1.1.1.1", "1.1", PatientID="ID-Ł")
    stored_for("1.2.1.1", "1.2", PatientID="ID-X")
    found = Result("-p", "caller", "dicom", "scu", "get", "--patient-id", "ID-Ł")
    assert (found.code, found.out) == (0, "completed=1 failed=0 warning=0\n"), found.err
    assert archived("caller") == ["1.1.1.1"]


def test_a_filter_that_is_not_text_is_not_sent(scu: int) -> None:
    """As an argument of bytes that are not UTF-8 arrives."""
    found = Result("dicom", "scu", "find", "--patient-name", "a\udcff")
    assert found.code == 1
    assert "[FAIL] a filter holds what is not text" in found.err


def test_a_date_with_another_kind_of_dash_is_refused_in_a_line(
    listener: ScpListener, scu: int
) -> None:
    """A date goes in plain ASCII, so this one can't be sent."""
    found = Result("dicom", "scu", "find", "--study-date", "20260101\u201320260102")
    assert found.code == 1
    assert "[FAIL] the StudyDate filter holds a character that is not ASCII" in found.err


def test_store_passes_over_a_link_to_another_folder_that_is_named(
    listener: ScpListener, scu: int, tmp_path: Path
) -> None:
    """What it leads to is sent all the same."""
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    dicom_file(first, "1.2.3.1.1")
    dicom_file(second, "1.2.3.1.2")
    (first / "more").symlink_to(second)
    found = Result("dicom", "scu", "store", str(first), str(second))
    assert (found.code, found.out) == (0, "sent=2 failed=0 total=2\n"), found.err


def test_store_says_a_linked_folder_was_not_sent(
    listener: ScpListener, scu: int, tmp_path: Path
) -> None:
    """It is not gone into, so it is counted as failed; named, it is sent."""
    folder, elsewhere = tmp_path / "study", tmp_path / "elsewhere"
    folder.mkdir()
    elsewhere.mkdir()
    dicom_file(folder, "1.2.3.1.1")
    dicom_file(elsewhere, "1.2.3.1.2")
    (folder / "series").symlink_to(elsewhere)
    found = Result("dicom", "scu", "store", str(folder))
    assert (found.code, found.out) == (1, "sent=1 failed=1 total=2\n")
    assert f"[FAIL] {folder / 'series'}: a link to a folder" in found.err
    found = Result("dicom", "scu", "store", str(folder / "series"))
    assert (found.code, found.out) == (0, "sent=1 failed=0 total=1\n"), found.err


def test_store_passes_over_a_link_to_what_it_sends_anyway(
    listener: ScpListener, scu: int, tmp_path: Path
) -> None:
    """Such as `latest`, beside the folder it leads to."""
    folder = tmp_path / "study"
    (folder / "series").mkdir(parents=True)
    dicom_file(folder / "series", "1.2.3.1.1")
    (folder / "latest").symlink_to(folder / "series")
    found = Result("dicom", "scu", "store", str(folder))
    assert (found.code, found.out) == (0, "sent=1 failed=0 total=1\n"), found.err


class Peer:
    """A system that notes what it is asked. It answers an echo and, unless it hangs up at the
    asking, whatever query context it is offered, with nothing found."""

    def __init__(self, hang_up: bool = False) -> None:
        self.port = free_port()
        self.offered: list[str] = []
        self.requests: list[str] = []
        self._hang_up = hang_up
        entity = AE(ae_title="PEER")
        entity.acse_timeout = 2
        for sop_class in (
            Verification,
            StudyRootQueryRetrieveInformationModelFind,
            StudyRootQueryRetrieveInformationModelGet,
            StudyRootQueryRetrieveInformationModelMove,
            SECONDARY_CAPTURE,
        ):
            entity.add_supported_context(sop_class)
        self.server = entity.start_server(
            ("127.0.0.1", self.port),
            block=False,
            evt_handlers=[
                (evt.EVT_REQUESTED, self._asked),
                (evt.EVT_C_ECHO, self._echo),
                (evt.EVT_C_FIND, self._nothing),
                (evt.EVT_C_GET, self._nothing),
                (evt.EVT_C_MOVE, self._nothing),
            ],
        )

    def _asked(self, event: Any) -> None:
        for context in event.assoc.requestor.requested_contexts:
            self.offered += context.transfer_syntax
        if self._hang_up:
            event.assoc.abort()

    def _echo(self, event: Any) -> int:
        self.requests.append("echo")
        return 0x0000

    def _nothing(self, event: Any) -> Iterator[Any]:
        self.requests.append(event.event.name)
        yield 0xA801, None  # "unknown destination" to a C-MOVE; a refusal to the rest

    @property
    def remote(self) -> Remote:
        return Remote("127.0.0.1", self.port, "PEER")

    def close(self) -> None:
        self.server.shutdown()


ASKING = {
    "echo": lambda settings, remote: c_echo(settings, remote),
    "find": lambda settings, remote: c_find(
        settings, remote, query(PatientID="x"), "study", "STUDY"
    ),
    "move": lambda settings, remote: c_move(
        settings, remote, query(StudyInstanceUID="1.2"), "study", "STUDY", "DEST"
    ),
    "get": lambda settings, remote: c_get(
        settings,
        remote,
        query(StudyInstanceUID="1.2"),
        "study",
        "STUDY",
        LazyArchive(archive_dir("default")),
    ),
}


@pytest.mark.parametrize(
    "listed", [[], ["Deflated Explicit VR Little Endian", "Explicit VR Little Endian"]]
)
@pytest.mark.parametrize("operation", ASKING)
def test_no_deflated_syntax_is_asked_for(operation: str, listed: list[str]) -> None:
    """What a system sends in one is inflated without a limit."""
    peer = Peer(hang_up=True)
    settings = ScuSettings(ae_title="SOLITUDE_SCU", timeout=5, transfer_syntaxes=listed)
    try:
        with pytest.raises(DicomError):
            ASKING[operation](settings, peer.remote)
    finally:
        peer.close()
    assert str(ExplicitVRLittleEndian) in peer.offered
    assert str(DeflatedExplicitVRLittleEndian) not in peer.offered


@pytest.mark.parametrize("operation", ASKING)
def test_a_system_that_answers_in_deflate_unasked_is_hung_up_on(
    operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The network library takes whatever syntax the other side names, offered or not."""
    from pynetdicom import acse

    negotiate = acse.negotiate_as_acceptor

    def deflating(*args: Any) -> Any:
        contexts, roles = negotiate(*args)
        for context in contexts:
            if context.result == 0:
                context.transfer_syntax = [DeflatedExplicitVRLittleEndian]
        return contexts, roles

    monkeypatch.setattr(acse, "negotiate_as_acceptor", deflating)
    peer = Peer()
    settings = ScuSettings(ae_title="SOLITUDE_SCU", timeout=5)
    try:
        with pytest.raises(DicomError, match="a deflated syntax that was not offered"):
            ASKING[operation](settings, peer.remote)
    finally:
        peer.close()
    assert peer.requests == []


def test_get_with_only_a_deflated_syntax_listed_says_why() -> None:
    """There is then nothing an instance could be sent in."""
    settings = ScuSettings(
        ae_title="SOLITUDE_SCU", transfer_syntaxes=["Deflated Explicit VR Little Endian"]
    )
    with pytest.raises(InvalidValueError, match="Deflated"):
        ASKING["get"](settings, Remote("127.0.0.1", free_port(), "PEER"))


def test_store_still_offers_a_file_the_syntax_it_is_in(tmp_path: Path) -> None:
    """Nothing is received in answer to a C-STORE that would be inflated."""
    path = tmp_path / "deflated.dcm"
    instance(syntax=DeflatedExplicitVRLittleEndian).save_as(path, enforce_file_format=True)
    peer = Peer(hang_up=True)
    try:
        with pytest.raises(DicomError):
            c_store(ScuSettings(ae_title="SOLITUDE_SCU", timeout=5), peer.remote, [path])
    finally:
        peer.close()
    assert str(DeflatedExplicitVRLittleEndian) in peer.offered


def test_a_status_check_waits_its_turn(monkeypatch: pytest.MonkeyPatch) -> None:
    """An archive that accepts and never answers would otherwise hold a thread for each who asks."""
    from iamsupercb import turns

    monkeypatch.setattr(turns, "MAX_WAITING", 0)
    with socket.create_server(("127.0.0.1", 0)) as silent:
        port = silent.getsockname()[1]
        settings = ConnectionSettings(
            host="127.0.0.1", port=port, ae_title="A", remote_ae="B", timeout=1
        )
        with turns.turn(("127.0.0.1", port), 1, lambda: DicomError("held")):
            found = check_connection(settings)
        silent.settimeout(0.2)
        with pytest.raises(TimeoutError):
            silent.accept()  # nothing was dialled
    assert found == Reach(
        False, None, f"B at 127.0.0.1:{port} is being asked already: try again shortly"
    )
