import os
import re
from pathlib import Path

ABOUT = 300         # characters of a tool's description the model sees
MOST = 100          # how many tools are described


class Tools:
    """Programs in a folder, such as the tools, which the model is told of and runs in the shell, or the providers. Novum comes with some, and one
    of the agent's with the same name runs instead."""

    def __init__(self, own: Path | None, *built_in: Path) -> None:
        """The folders with them. own is that of the agent, or None to use only what novum comes with."""
        self._own, self._built_in = own, built_in

    def find(self, name: str) -> Path:
        """The one that runs. The shell finds the same one, because it skips those that are not executable too."""
        own = self._own and self._own / name
        return own if own and _runs(own) else self.built_in(name)

    def built_in(self, name: str) -> Path:
        """Where it is if novum comes with it."""
        return next((f / name for f in self._built_in if (f / name).is_file()), self._built_in[0] / name)

    def names(self) -> list[str]:
        """Those that can run."""
        return sorted(name for name in self._all() if _runs(self.find(name)))

    def _all(self) -> dict[str, Path]:
        return {f.name: f for folder in (*self._built_in, self._own) if folder for f in folder.glob("[!.]*")}

    def describe(self, without: str) -> str:
        """What each does, but for the one that the model does not run itself."""
        lines = []
        for name, file in sorted(self._all().items()):
            if name == without:
                continue
            try:
                runs = _runs(self.find(name))
                if runs or file.is_file():
                    lines.append(f"- {name}: {_about(self.find(name) if runs else file)}" + ("" if runs else " (cannot run, it is not executable)"))
            except OSError:
                pass
        if len(lines) > MOST:
            lines[MOST:] = [f"- and {len(lines) - MOST} more in {self._own}"]
        return "\n".join(["Your tools. Run them in the shell:", *lines]) if lines else ""


def _runs(program: Path) -> bool:
    return program.is_file() and os.access(program, os.X_OK)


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
