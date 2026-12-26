"""`dicom syntaxes` and `dicom render`."""

import logging
import os
from collections.abc import Iterator
from importlib.util import find_spec
from pathlib import Path

import pytest
from typer.testing import CliRunner

from dicom.datasets import instance
from iamsupercb.dicom.repo import files
from multitude.cli import app as multitude
from solitude.cli import app as solitude

needs_imaging = pytest.mark.skipif(
    find_spec("numpy") is None or find_spec("PIL") is None, reason="needs the imaging extra"
)


@pytest.fixture(autouse=True)
def restore_level() -> Iterator[None]:
    """Put the library's log level back after a command sets it."""
    library = logging.getLogger("iamsupercb")
    before = library.level
    yield
    library.setLevel(before)


@pytest.fixture
def image(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An image file, in the current folder."""
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "scan.dcm"
    path.write_bytes(files.encode(instance()))
    return path


def run(*args: str, code: int = 0, app: object = solitude) -> str:
    """Run `dicom`, check how it ended and return what it said."""
    result = CliRunner().invoke(app, ["dicom", *args])
    if result.exception and not isinstance(result.exception, SystemExit):
        raise result.exception
    assert result.exit_code == code, (result.stdout, result.stderr)
    return result.output


@pytest.mark.parametrize("app", [solitude, multitude], ids=["solitude", "multitude"])
def test_syntaxes(app: object) -> None:
    """Every one, with what can be done here."""
    lines = run("syntaxes", app=app).splitlines()
    rows = {line.split()[2]: line.split() for line in lines[1:] if line.startswith(("yes", "-"))}
    assert len(rows) == 45
    assert rows["1.2.840.10008.1.2.1"][:2] == ["yes", "yes"]
    assert rows["1.2.840.10008.1.2.5"][:2] == ["yes", "yes"]
    assert rows["1.2.840.10008.1.2.2"][:2] == ["yes", "-"]
    assert rows["1.2.840.10008.1.2.4.100"][:2] == ["-", "-"]
    assert "stored and sent as it is" in lines[-1]


@needs_imaging
def test_render(image: Path, tmp_path: Path) -> None:
    """To the file's name, or where told."""
    assert run("render", str(image)) == "scan.png\n"
    assert (tmp_path / "scan.png").read_bytes().startswith(b"\x89PNG")
    out = tmp_path / "other.png"
    assert run("render", str(image), "--out", str(out), "--center", "10", "--width", "20") == (
        f"{out}\n"
    )
    assert out.read_bytes() != (tmp_path / "scan.png").read_bytes()


@needs_imaging
@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--center", "1"], "give both --center and --width, or neither"),
        (["--width", "1"], "give both --center and --width, or neither"),
        (["--center", "1", "--width", "0"], "a window's width is more than 0"),
        (["--frame", "4"], "there is no frame 4"),
        (["--out", "none/scan.png"], "can't be written"),
        (["--out", "scan.dcm"], "that would write over the DICOM file"),
        (["--out", "link.png"], "that would write over the DICOM file"),
    ],
)
def test_render_refusals(image: Path, tmp_path: Path, args: list[str], message: str) -> None:
    """One line, and the DICOM file is left as it was."""
    os.symlink(image, tmp_path / "link.png")
    before = image.read_bytes()
    said = run("render", str(image), *args, code=1)
    assert message in said
    assert said.count("\n") == 1
    assert image.read_bytes() == before


@pytest.mark.parametrize("name", ["none.dcm", "junk.dcm", "."])
def test_a_file_that_is_not_dicom(tmp_path: Path, name: str) -> None:
    """One line."""
    (tmp_path / "junk.dcm").write_text("not DICOM")
    path = tmp_path / name
    assert run("render", str(path), code=1) == f"{path} can't be read as a DICOM file\n"


@needs_imaging
def test_render_into_a_folder_that_cannot_be_entered(image: Path, tmp_path: Path) -> None:
    """One line."""
    closed = tmp_path / "closed"
    closed.mkdir(mode=0o000)
    try:
        said = run("render", str(image), "--out", str(closed / "scan.png"), code=1)
    finally:
        closed.chmod(0o700)
    assert said == f"{closed / 'scan.png'} can't be written: Permission denied\n"
