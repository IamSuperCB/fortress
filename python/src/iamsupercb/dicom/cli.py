"""The `dicom` commands. The DICOM libraries load only when one runs."""

from pathlib import Path
from typing import Annotated

import typer

from iamsupercb.clikit import cli_errors, fail
from iamsupercb.dicom.archive_cli import archive_commands
from iamsupercb.dicom.errors import DicomError
from iamsupercb.dicom.scp.cli import scp_commands
from iamsupercb.dicom.scu.cli import scu_commands


def syntaxes() -> None:
    """List every transfer syntax, and what this install can do with it."""
    from iamsupercb.dicom.transcode import can_decode, can_encode
    from iamsupercb.dicom.transfer_syntaxes import all_transfer_syntaxes

    typer.echo(f"{'decode':7}{'encode':7}{'UID':28}name")
    for uid in all_transfer_syntaxes():
        decode, encode = ("yes" if able(uid) else "-" for able in (can_decode, can_encode))
        typer.echo(f"{decode:7}{encode:7}{uid:28}{uid.name}")
    typer.echo(
        "\nEvery one can be stored and sent as it is. `encode` is what conversion can make "
        "without loss."
    )


def render(
    file: Annotated[Path, typer.Argument(help="A DICOM file holding an image.")],
    out: Annotated[
        Path | None, typer.Option("--out", help="The PNG to write; FILE's name with .png.")
    ] = None,
    frame: Annotated[int, typer.Option("--frame", help="Which frame, from 0.")] = 0,
    center: Annotated[float | None, typer.Option("--center", help="The window's center.")] = None,
    width: Annotated[float | None, typer.Option("--width", help="The window's width.")] = None,
) -> None:
    """Draw a frame of an image as a PNG."""
    from iamsupercb.dicom.render import render_png
    from iamsupercb.dicom.repo import files

    if (center is None) != (width is None):
        fail("give both --center and --width, or neither")
    target = out or Path(f"{file.stem}.png")
    with cli_errors():
        try:
            dataset = files.read(file)
        except (FileNotFoundError, DicomError):
            fail(f"{file} can't be read as a DICOM file")
        window = None if center is None else (center, width)
        data = render_png(dataset, frame, window)
    try:
        if target.exists() and target.samefile(file):
            fail("that would write over the DICOM file: name another with --out")
        target.write_bytes(data)
    except OSError as error:
        fail(f"{target} can't be written: {error.strerror}")
    typer.echo(target)


def dicom_commands() -> typer.Typer:
    """The `dicom` group."""
    group = typer.Typer(
        no_args_is_help=True, help="DICOM: the archive, conversion, drawing and networking."
    )
    group.command()(syntaxes)
    group.command()(render)
    group.add_typer(archive_commands(), name="archive")
    group.add_typer(scp_commands(), name="scp")
    group.add_typer(scu_commands(), name="scu")
    return group
