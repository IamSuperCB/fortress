"""The Mermaid diagrams of a note, drawn by the installed mermaid-cli."""

import contextlib
import os
import re
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

from iamsupercb.errors import NoteError

TIMEOUT_SECONDS = 180
# How long mermaid-cli has to close its browser before it is killed.
GRACE_SECONDS = 5
FORMATS = ("svg", "png")
# A fence may be inside a list, so any indentation opens one.
_FENCE = re.compile(r"^([ \t]*)(`{3,}|~{3,})(.*)$")


def mermaid_blocks(text: str) -> list[str]:
    """The content of each fenced code block tagged `mermaid`."""
    blocks: list[str] = []
    fence, indent, wanted = "", 0, False
    body: list[str] = []
    for line in text.replace("\r\n", "\n").split("\n"):
        found = _FENCE.match(line)
        if not fence:
            if found is None or (found[2][0] == "`" and "`" in found[3]):
                continue
            fence, indent = found[2], len(found[1])
            wanted = found[3].split()[:1] == ["mermaid"]
            body = []
        elif (
            found is not None
            and found[2].startswith(fence)
            and len(found[1]) <= indent + 3
            and not found[3].strip()
        ):
            if wanted:
                blocks.append("\n".join(body))
            fence = ""
        else:
            body.append(line[min(indent, len(line) - len(line.lstrip())) :])
    if fence and wanted:  # a block that is never closed runs to the end
        blocks.append("\n".join(body))
    return [block for block in blocks if block.strip()]


def _mermaid_cli() -> str:
    """The installed `mmdc`."""
    found = shutil.which("mmdc")
    if found is None:
        raise NoteError(
            "drawing diagrams needs mermaid-cli, which is not installed: "
            "npm install -g @mermaid-js/mermaid-cli"
        )
    return found


def _stop(process: subprocess.Popen) -> None:
    """End mermaid-cli and the browser it started."""
    # SIGTERM first: mermaid-cli closes its browser, which is in a group of its own.
    process.terminate()
    try:
        process.wait(timeout=GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def _draw(program: str, source: Path, target: Path) -> None:
    """Draw one diagram."""
    with subprocess.Popen(
        [program, "--input", str(source), "--output", str(target)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        start_new_session=True,
    ) as process:
        try:
            _, errors = process.communicate(timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            raise NoteError(f"mermaid-cli took over {TIMEOUT_SECONDS} seconds") from None
        finally:
            if process.poll() is None:
                _stop(process)
    if process.returncode != 0 or not target.is_file():
        lines = errors.decode(errors="replace").strip().splitlines()
        reason = next((line for line in lines if "Error" in line), lines[-1] if lines else "")
        raise NoteError(f"mermaid-cli failed: {reason}" if reason else "mermaid-cli failed")


def draw_diagrams(blocks: list[str], folder: Path, stem: str, fmt: str = "svg") -> list[Path]:
    """Draw each block to `folder` as `<stem>-<number>.<fmt>`, and only if all can be drawn."""
    if fmt not in FORMATS:
        raise NoteError("diagrams are drawn as svg or png")
    program = _mermaid_cli()
    with tempfile.TemporaryDirectory() as scratch:
        drawn = []
        for number, block in enumerate(blocks, start=1):
            source = Path(scratch) / f"{number}.mmd"
            source.write_text(block, encoding="utf-8")
            target = source.with_suffix(f".{fmt}")
            try:
                _draw(program, source, target)
            except OSError as error:
                raise NoteError(f"mermaid-cli can't be run: {error.strerror}") from None
            except NoteError as error:
                raise NoteError(f"diagram {number}: {error}") from None
            drawn.append(target)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            return [
                Path(shutil.move(target, folder / f"{stem}-{number}.{fmt}"))
                for number, target in enumerate(drawn, start=1)
            ]
        except OSError as error:
            raise NoteError(f"the diagrams can't be written: {error.strerror}") from None
