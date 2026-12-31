"""The `dicom scu` commands. They use the settings and archive of the profile given by `-p`."""

import contextlib
import os
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

from iamsupercb import profiles
from iamsupercb.clikit import cli_errors, fail
from iamsupercb.dicom.errors import DicomError, InvalidQueryError
from iamsupercb.dicom.filter_options import (
    InstanceUID,
    Modality,
    PatientID,
    PatientName,
    SeriesUID,
    StudyDate,
    StudyUID,
    query_from,
)
from iamsupercb.errors import CoreError

if TYPE_CHECKING:
    from pydicom.dataset import Dataset

    from iamsupercb.dicom.scu.association import Outcome, Remote
    from iamsupercb.dicom.scu.settings import ScuSettings

Host = Annotated[
    str | None, typer.Option("--host", help="The remote's host, instead of the settings'.")
]
Port = Annotated[int | None, typer.Option("--port", min=1, max=65535, help="Its port.")]
RemoteTitle = Annotated[str | None, typer.Option("--remote-ae-title", help="Its AE title.")]
LocalTitle = Annotated[
    str | None, typer.Option("--local-ae-title", help="The AE title to call as.")
]
Model = Annotated[str | None, typer.Option("--query-model", help="study (the default) or patient.")]
Level = Annotated[
    str | None, typer.Option("--query-retrieve-level", help="PATIENT, STUDY, SERIES or IMAGE.")
]
Syntaxes = Annotated[
    list[str] | None,
    typer.Option("--transfer-syntax", help="Offer only this one. May be repeated."),
]

_MEANINGS = {
    0xA700: "the remote is out of resources",
    0xA801: "the remote does not know that destination, or can't reach it",
    0xA900: "the remote can't use that identifier",
    0xB000: "some of it was not sent",
    0xFE00: "it was cancelled",
}


@contextlib.contextmanager
def _failures() -> Iterator[None]:
    """Report a failure as a `[FAIL]` line."""
    try:
        yield
    except CoreError as error:
        fail(f"[FAIL] {error}")


def _failed_status(code: int | None) -> str:
    """The line for a final status that is not success."""
    if code is None:
        return "[FAIL] no final answer: the remote stopped responding"
    meaning = _MEANINGS.get(code, "the remote could not do it")
    return f"[FAIL] status=0x{code:04X} {meaning}"


def _setup(
    host: str | None,
    port: int | None,
    remote_ae_title: str | None,
    transfer_syntax: list[str] | None = None,
) -> tuple["ScuSettings", "Remote"]:
    """The profile's settings, changed for this run, and the system to ask."""
    from iamsupercb.dicom.scu.association import resolve_remote
    from iamsupercb.dicom.scu.settings import load_scu_settings
    from iamsupercb.dicom.transfer_syntaxes import normalize_transfer_syntaxes

    settings = load_scu_settings()
    if transfer_syntax:
        settings = settings.model_copy(
            update={"transfer_syntaxes": normalize_transfer_syntaxes(transfer_syntax)}
        )
    return settings, resolve_remote(settings, host, port, remote_ae_title)


def _printable(value: object) -> str:
    """A remote's value, safe to put on a terminal line."""
    from iamsupercb.dicom.repo import matching

    return "".join(c if c.isprintable() else "?" for c in "\\".join(matching.values(value)))


def _retrieval(
    filters: dict[str, str | None], model: str | None, level: str | None
) -> tuple["Dataset", str, str]:
    """The identifier, model and level of a get or move, which must name what it wants."""
    from iamsupercb.dicom.scp.retrieval import names_what_to_retrieve
    from iamsupercb.dicom.sop_classes import check_level

    query = query_from(filters)
    if level is None:
        # The most specific thing that was named.
        named = (
            ("SOPInstanceUID", "IMAGE"),
            ("SeriesInstanceUID", "SERIES"),
            ("StudyInstanceUID", "STUDY"),
            ("PatientID", "PATIENT"),
        )
        level = next((found for keyword, found in named if keyword in query), "STUDY")
    model = model or ("patient" if level.upper() == "PATIENT" else "study")
    level = check_level(level, model)
    query.QueryRetrieveLevel = level
    if not names_what_to_retrieve(query, model):
        raise InvalidQueryError(
            f"name exactly, without * or ?, which {level.lower()} to fetch: "
            "see the --...-uid and --patient-id options"
        )
    return query, model, level


def _report(outcome: "Outcome") -> None:
    """Print how a get or move ended, and exit 1 unless it succeeded."""
    from iamsupercb.dicom.scu.association import operation_succeeded

    if not operation_succeeded(outcome.status):
        typer.echo(_failed_status(outcome.status), err=True)
    typer.echo(outcome)
    if not operation_succeeded(outcome.status):
        raise typer.Exit(1)


def echo(
    host: Host = None,
    port: Port = None,
    remote_ae_title: RemoteTitle = None,
    local_ae_title: LocalTitle = None,
) -> None:
    """Ask a system whether it is there."""
    from iamsupercb.dicom.scu.association import operation_succeeded
    from iamsupercb.dicom.scu.echo import c_echo

    with _failures():
        settings, remote = _setup(host, port, remote_ae_title)
        code = c_echo(settings, remote, local_ae_title)
    if not operation_succeeded(code):
        fail(f"{_failed_status(code)} ({remote})")
    typer.echo("[PASS] status=0x0000")


def _sent_anyway(link: Path, folder: Path) -> bool:
    """Whether what a link leads to is in the folder, where the walk finds it without the link."""
    target, real = Path(os.path.realpath(link)), Path(os.path.realpath(folder))
    if not target.is_relative_to(real):
        return False
    return not any(part.startswith(".") for part in target.relative_to(real).parts)


def _walk(folder: Path, unfollowed: list[Path]) -> Iterator[Path]:
    """Every file in a folder, hidden ones aside. A link to a folder is not gone into, as it may
    lead anywhere: it is added to `unfollowed`, unless what it leads to is found anyway."""

    def refuse(error: OSError) -> None:
        # Skipping it would report success for files that were never sent.
        raise DicomError(f"{error.filename} can't be read: {error.strerror}")

    for root, folders, names in os.walk(folder, onerror=refuse):
        folders[:] = sorted(name for name in folders if not name.startswith("."))
        links = (Path(root, name) for name in folders if os.path.islink(os.path.join(root, name)))
        unfollowed.extend(link for link in links if not _sent_anyway(link, folder))
        yield from (Path(root, name) for name in sorted(names) if not name.startswith("."))


def store(
    paths: Annotated[list[Path], typer.Argument(help="DICOM files, or folders of them.")],
    host: Host = None,
    port: Port = None,
    remote_ae_title: RemoteTitle = None,
    local_ae_title: LocalTitle = None,
    transfer_syntax: Syntaxes = None,
) -> None:
    """Send files to a system."""
    from iamsupercb.dicom.scu.store import c_store

    with _failures():
        settings, remote = _setup(host, port, remote_ae_title, transfer_syntax)
        wanted: list[Path] = []
        unfollowed: list[Path] = []
        for path in paths:
            # Not `path.is_dir()`, which raises for a path in a folder that can't be entered.
            wanted += _walk(path, unfollowed) if os.path.isdir(path) else [path]
        done = c_store(settings, remote, wanted, local_ae_title)
    # Counted as failed: what is behind them was not sent.
    done.total += len(unfollowed)
    done.failures += [
        (link, "a link to a folder, which is not followed: name it to send it")
        for link in unfollowed
    ]
    for path, reason in done.failures:
        typer.echo(f"[FAIL] {path}: {reason}", err=True)
    if done.error:
        typer.echo(f"[FAIL] {done.error}", err=True)
    typer.echo(done)
    if done.failed:
        raise typer.Exit(1)


def find(
    patient_id: PatientID = None,
    patient_name: PatientName = None,
    study_instance_uid: StudyUID = None,
    series_instance_uid: SeriesUID = None,
    sop_instance_uid: InstanceUID = None,
    modality: Modality = None,
    study_date: StudyDate = None,
    query_model: Model = None,
    query_retrieve_level: Level = None,
    host: Host = None,
    port: Port = None,
    remote_ae_title: RemoteTitle = None,
    local_ae_title: LocalTitle = None,
) -> None:
    """Ask a system what it holds."""
    from iamsupercb.dicom.scu.association import operation_succeeded
    from iamsupercb.dicom.scu.find import c_find
    from iamsupercb.dicom.sop_classes import LEVEL_KEYS, check_level

    with _failures():
        query = query_from(
            {
                "PatientID": patient_id,
                "PatientName": patient_name,
                "StudyInstanceUID": study_instance_uid,
                "SeriesInstanceUID": series_instance_uid,
                "SOPInstanceUID": sop_instance_uid,
                "Modality": modality,
                "StudyDate": study_date,
            }
        )
        level = query_retrieve_level or "STUDY"
        model = query_model or ("patient" if level.upper() == "PATIENT" else "study")
        level = check_level(level, model)
        settings, remote = _setup(host, port, remote_ae_title)
        code, found, unreadable = c_find(settings, remote, query, model, level, local_ae_title)
    if not operation_succeeded(code):
        typer.echo(_failed_status(code), err=True)
    # The level's keys, then whatever else was filtered on.
    keywords = dict.fromkeys((*LEVEL_KEYS[level], *(element.keyword for element in query)))
    for match in found:
        line = (f"{key}={_printable(match.get(key))}" for key in keywords if key in match)
        typer.echo(" ".join(line))
    typer.echo(f"found={len(found)}")
    if unreadable:
        typer.echo("[FAIL] some of what the remote sent can't be read, and is left out", err=True)
    if unreadable or not operation_succeeded(code):
        raise typer.Exit(1)


def get(
    patient_id: PatientID = None,
    patient_name: PatientName = None,
    study_instance_uid: StudyUID = None,
    series_instance_uid: SeriesUID = None,
    sop_instance_uid: InstanceUID = None,
    modality: Modality = None,
    study_date: StudyDate = None,
    query_model: Model = None,
    query_retrieve_level: Level = None,
    host: Host = None,
    port: Port = None,
    remote_ae_title: RemoteTitle = None,
    local_ae_title: LocalTitle = None,
    transfer_syntax: Syntaxes = None,
) -> None:
    """Fetch from a system into the profile's archive."""
    from iamsupercb.dicom.repo.factory import archive_of
    from iamsupercb.dicom.scu.get import c_get

    with _failures():
        query, model, level = _retrieval(
            {
                "PatientID": patient_id,
                "PatientName": patient_name,
                "StudyInstanceUID": study_instance_uid,
                "SeriesInstanceUID": series_instance_uid,
                "SOPInstanceUID": sop_instance_uid,
                "Modality": modality,
                "StudyDate": study_date,
            },
            query_model,
            query_retrieve_level,
        )
        settings, remote = _setup(host, port, remote_ae_title, transfer_syntax)
        archive = archive_of()
        outcome = c_get(settings, remote, query, model, level, archive, local_ae_title)
    _report(outcome)


def move(
    destination: Annotated[
        str, typer.Option("--destination", help="The AE title the remote is to send to.")
    ],
    patient_id: PatientID = None,
    patient_name: PatientName = None,
    study_instance_uid: StudyUID = None,
    series_instance_uid: SeriesUID = None,
    sop_instance_uid: InstanceUID = None,
    modality: Modality = None,
    study_date: StudyDate = None,
    query_model: Model = None,
    query_retrieve_level: Level = None,
    host: Host = None,
    port: Port = None,
    remote_ae_title: RemoteTitle = None,
    local_ae_title: LocalTitle = None,
) -> None:
    """Have a system send to another."""
    from iamsupercb.dicom.scu.move import c_move

    with _failures():
        query, model, level = _retrieval(
            {
                "PatientID": patient_id,
                "PatientName": patient_name,
                "StudyInstanceUID": study_instance_uid,
                "SeriesInstanceUID": series_instance_uid,
                "SOPInstanceUID": sop_instance_uid,
                "Modality": modality,
                "StudyDate": study_date,
            },
            query_model,
            query_retrieve_level,
        )
        settings, remote = _setup(host, port, remote_ae_title)
        outcome = c_move(settings, remote, query, model, level, destination, local_ae_title)
    _report(outcome)


def scu_commands() -> typer.Typer:
    """The `dicom scu` group."""
    group = typer.Typer(no_args_is_help=True, help="Ask other DICOM systems, as this profile.")

    @group.callback()
    def use_profile(context: typer.Context) -> None:
        """Ask other DICOM systems, as this profile."""
        with cli_errors():
            profiles.set_profile(context.obj)

    for command in (echo, store, find, get, move):
        group.command()(command)
    return group
