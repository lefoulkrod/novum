from collections.abc import Callable
from pathlib import Path

from novum.logs import Logs
from novum.problems import Problems

HOW = ("Novum is in recovery mode. The originals of Chat and the tools run, and nothing in the agent's home is loaded. It is all still there: "
       "apps with their data, such as Chat with its conversations, in {home}/apps, tools in {home}/tools, and {home}/layout.json, {home}/style.css and "
       "{home}/.profile. This conversation is kept apart from those. `original restore NAME` puts the original of an app or a tool back. ")
REPAIR = "Repair what is wrong, then run `recovery off`. This is why it started:\n"
STAY = "Do not end it by yourself. When the user asks for that, run `recovery off`.\n"
BY_USER = "The user started it."


class Recovery:
    """It is on when its file is there. The file says why. The launcher, start.sh, also makes it when the core keeps stopping."""

    def __init__(self, file: Path, home: Path, problems: Problems, logs: Logs, restart: Callable[[], None]) -> None:
        self._file, self._problems, self._logs, self._restart = file, problems, logs, restart
        self.why: str | None = None         # None if it is off
        self.id, self.by_user = "", False   # another id each time it starts
        if file.exists():
            self.id = str(int(file.stat().st_mtime))
            self.why = (file.read_text(errors="replace").strip() if file.is_file() else "") or BY_USER
            self.by_user = self.why.startswith(BY_USER)
            problems.set("novum", HOW.format(home=home) + (STAY if self.by_user else REPAIR) + self.why)

    def enter(self, why: str | None) -> bool:
        """Starts novum again in recovery mode, unless it is on. Without a why, the user did it, and the agent leaves it on.
        What was wrong until now is kept, because it cannot be seen from there."""
        change = self.why is None
        if change:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            self._file.write_text("\n".join([why or BY_USER, *(f"Problem in {what}: {wrong}" for what, wrong in self._problems.all().items())]) + "\n")
            self._logs.say(f"recovery mode is turned on. {why or BY_USER}")
            self._restart()
        return change

    def leave(self) -> bool:
        change = self.why is not None
        if change:
            if self._file.is_dir():
                self._file.rename(self._file.with_name(self._file.name + ".old"))
            self._file.unlink(missing_ok=True)
            self._logs.say("recovery mode is turned off")
            self._restart()
        return change
