"""Finding Mermaid diagrams and handing them to mermaid-cli."""

import os
import sys
import time
from pathlib import Path

import pytest

from iamsupercb.errors import NoteError
from iamsupercb.notes import export
from iamsupercb.notes.export import draw_diagrams, mermaid_blocks

# Writes its input to its output, or does what the diagram's first word asks.
FAKE_MMDC = f"""#!{sys.executable}
import pathlib, subprocess, sys, time
args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
text = pathlib.Path(args["--input"]).read_text()
if text.startswith("broken"):
    sys.stderr.write("\\nUnknownDiagramError: no such diagram\\n    at somewhere\\n")
    sys.exit(1)
if text.startswith("silent"):
    sys.exit(1)
if text.startswith("stubborn"):
    __import__("signal").signal(15, 1)  # ignore SIGTERM
if text.startswith(("slow", "stubborn")):
    pathlib.Path(text.split()[1]).write_text(str(__import__("os").getpid()))
    time.sleep(60)
pathlib.Path(args["--output"]).write_text("drawn " + text)
"""


@pytest.fixture
def mmdc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A stand-in for mermaid-cli, first on the path."""
    folder = tmp_path / "bin"
    folder.mkdir()
    program = folder / "mmdc"
    program.write_text(FAKE_MMDC)
    program.chmod(0o755)
    monkeypatch.setenv("PATH", str(folder), prepend=os.pathsep)
    return program


def block(body: str, fence: str = "```", tag: str = "mermaid") -> str:
    """A fenced code block."""
    return f"{fence}{tag}\n{body}\n{fence}\n"


@pytest.mark.parametrize(
    ("text", "found"),
    [
        (block("a"), ["a"]),
        (f"before\n{block('a')}between\n{block('b', '~~~')}after", ["a", "b"]),
        (block("a", tag=" Mermaid "), []),
        (block("a", tag=" mermaid {theme: dark}"), ["a"]),
        (block("a", tag="python"), []),
        (block("a", tag="mermaidjs"), []),
        (block("a\n```\nb", "````"), ["a\n```\nb"]),
        (f"````md\n{block('a')}````\n", []),
        ("```mermaid\nnever closed", ["never closed"]),
        ("```\nnever closed\n```mermaid\n", []),
        (block(""), []),
        ("``` mermaid `inline` ```\n" + block("a"), ["a"]),
        ("1. item\n\n    ```mermaid\n    a\n      b\n    ```\n", ["a\n  b"]),
        ("```mermaid\r\na\r\n```\r\n", ["a"]),
        ("```mermaid\na\n```python\n```\n", ["a\n```python"]),
    ],
)
def test_finding_the_diagrams(text: str, found: list[str]) -> None:
    """Fenced blocks tagged `mermaid`, and nothing inside another block."""
    assert mermaid_blocks(text) == found


def test_drawing(mmdc: Path, tmp_path: Path) -> None:
    """One file for each diagram, numbered."""
    out = tmp_path / "out" / "deeper"
    drawn = draw_diagrams(["one", "two"], out, "note", "png")
    assert drawn == [out / "note-1.png", out / "note-2.png"]
    assert drawn[1].read_text() == "drawn two"


@pytest.mark.parametrize(
    ("diagram", "message"),
    [
        ("broken", "diagram 2: mermaid-cli failed: UnknownDiagramError: no such diagram"),
        ("silent", "diagram 2: mermaid-cli failed"),
    ],
)
def test_a_diagram_that_cannot_be_drawn(
    mmdc: Path, tmp_path: Path, diagram: str, message: str
) -> None:
    """Named by its number, and nothing is written."""
    with pytest.raises(NoteError) as raised:
        draw_diagrams(["fine", diagram], tmp_path / "out", "note")
    assert str(raised.value) == message
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("kind", ["slow", "stubborn"])
def test_a_drawing_that_takes_too_long(
    mmdc: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """It is stopped, by force if it won't close."""
    monkeypatch.setattr(export, "TIMEOUT_SECONDS", 1)
    monkeypatch.setattr(export, "GRACE_SECONDS", 1)
    pid_file = tmp_path / "pid"
    started = time.monotonic()
    with pytest.raises(NoteError, match="took over 1 seconds"):
        draw_diagrams([f"{kind} {pid_file}"], tmp_path / "out", "note")
    assert time.monotonic() - started < 15
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid_file.read_text()), 0)


def test_what_stops_a_drawing(mmdc: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Another format, a place that can't be written, or no mermaid-cli."""
    with pytest.raises(NoteError, match="svg or png"):
        draw_diagrams(["a"], tmp_path, "note", "pdf")
    (tmp_path / "file").write_text("")
    with pytest.raises(NoteError, match="can't be written"):
        draw_diagrams(["a"], tmp_path / "file", "note")
    mmdc.write_text("#!/nowhere\n")
    with pytest.raises(NoteError, match="can't be run"):
        draw_diagrams(["a"], tmp_path / "out", "note")
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    with pytest.raises(NoteError, match="npm install -g @mermaid-js/mermaid-cli"):
        draw_diagrams(["a"], tmp_path / "out", "note")
