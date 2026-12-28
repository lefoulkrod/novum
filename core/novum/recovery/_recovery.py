from collections.abc import Callable
from pathlib import Path

from novum.problems import Problems

HOW = ("Novum is in recovery mode. It runs only what shipped. The agent's own tools, apps, plugins, layout, style and shell profile are still "
       "there, but are not loaded. Repair what is wrong, then run `recovery off`. This is why it started:\n")


class Recovery:
    """It is on when its file is there. The file says why. The launcher, start.sh, also makes it when the core keeps stopping."""

    def __init__(self, file: Path, problems: Problems, restart: Callable[[], None]) -> None:
        self._file, self._problems, self._restart = file, problems, restart
        self.why: str | None = None         # None if it is off
        if file.exists():
            self.why = (file.read_text(errors="replace").strip() if file.is_file() else "") or "It does not say."
            problems.set("novum", HOW + self.why)

    def enter(self, why: str) -> bool:
        """Starts novum again in recovery mode, unless it is on. What was wrong until now is kept, because it cannot be seen from there."""
        change = self.why is None
        if change:
            self._file.write_text("\n".join([why, *(f"Problem in {what}: {wrong}" for what, wrong in self._problems.all().items())]) + "\n")
            self._restart()
        return change

    def leave(self) -> bool:
        change = self.why is not None
        if change:
            if self._file.is_dir():
                self._file.rename(self._file.with_name(self._file.name + ".old"))
            self._file.unlink(missing_ok=True)
            self._restart()
        return change
