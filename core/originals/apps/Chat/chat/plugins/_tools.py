import os
import re
from pathlib import Path

from chat.programs import program_of

ABOUT = 300         # characters of a tool's description the model sees
MOST = 100          # how many tools are described


class Tools:
    """Programs in a folder, or folders in it with a program called run. The model is told what each one is for, and runs it in the shell."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def describe(self) -> str:
        lines = []
        for f in sorted(self._folder.glob("[!.]*")):
            try:
                program = program_of(f)
                if program.is_file():
                    lines.append(f"- {f.name}: {_about(program)}" + ("" if os.access(program, os.X_OK) else " (cannot run, it is not executable)"))
                elif f.is_dir():
                    lines.append(f"- {f.name}: (cannot run, it is a folder without a program called run)")
            except OSError:
                pass
        if len(lines) > MOST:
            lines[MOST:] = [f"- and {len(lines) - MOST} more in {self._folder}"]
        return "\n".join(["Your tools. Run them in the shell:", *lines]) if lines else ""


def _about(file: Path) -> str:
    """The first comment in a program."""
    with file.open("rb") as f:
        lines = f.read(2000).decode(errors="replace").splitlines()
    opened = False      # a comment that began on a line of its own
    for line in map(str.strip, lines):
        if not line or line.startswith("#!") or "coding:" in line:
            continue
        mark = re.match(r"#+|//+|/\*+|\"{3}|'{3}|--|;+", line)
        if not mark and not opened:
            break
        text = re.sub(r"(\"{3}|'{3}|\*/)$", "", line[mark.end():] if mark else line).strip()
        if text:
            return text[:ABOUT] + ("…" if len(text) > ABOUT else "")
        opened = True
    return "(no description, its first comment should say what it does)"
