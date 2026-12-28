import shlex
from pathlib import Path


class Tools:
    """Commands. Each is a program, or a folder with a program called run. A folder is not a command to a shell, so commands is a folder with one for
    each of those. It must be in the PATH."""

    def __init__(self, folder: Path, commands: Path) -> None:
        self.folder, self._commands = folder, commands

    def folders(self) -> list[Path]:
        return [f for f in sorted(self.folder.glob("[!.]*")) if f.is_dir()]

    def make_commands(self) -> None:
        self._commands.mkdir(parents=True, exist_ok=True)
        # Not links, so that the program knows which folder it is in
        wanted = {f.name: f'#!/bin/sh\nexec {shlex.quote(str(f / "run"))} "$@"\n' for f in self.folders() if (f / "run").is_file()}
        for old in self._commands.iterdir():
            if old.name not in wanted:
                old.unlink()
        for name, text in wanted.items():
            file = self._commands / name
            if not file.exists() or file.read_bytes() != text.encode():
                making = self._commands / f".{name}"
                making.write_text(text)
                making.chmod(0o755)
                making.replace(file)
