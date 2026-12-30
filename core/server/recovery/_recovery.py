from collections.abc import Callable
from pathlib import Path

from server.logs import Logs
from server.problems import Problems

HOW = ("The user started recovery mode. Only the built-in Chat and tools run, and nothing in the agent's home is loaded. It is all still there: "
       "apps with their data, such as Chat with its conversations, in {home}/apps, tools in {home}/tools, and {home}/layout.json, {home}/look.json, {home}/looks, {home}/style.css and "
       "{home}/.profile. This conversation is kept apart from those. Deleting the agent's version of Chat or a tool brings the built-in one back, but "
       "{home}/apps/Chat/data has the conversations and must stay. "
       "Repair nothing until the user asks for it, and run `recovery off` when the user wants to leave. {wrong}")


class Recovery:
    """The user starts it. It is on when its file is there, which says what was wrong until then."""

    def __init__(self, file: Path, home: Path, problems: Problems, logs: Logs, restart: Callable[[], None]) -> None:
        self._file, self._problems, self._logs, self._restart = file, problems, logs, restart
        self.on = file.exists()
        self.id = str(int(file.stat().st_mtime)) if self.on else ""     # another one each time it starts
        if self.on:
            wrong = file.read_text().strip()
            problems.set("novum", HOW.format(home=home, wrong=f"This was wrong when it started:\n{wrong}" if wrong else "Novum knew of no problem when it started."), most=None)

    def enter(self) -> bool:
        """Starts novum again in recovery mode, unless it is on. What was wrong until now is kept, because it cannot be seen from there."""
        change = not self.on
        if change:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            self._file.write_text("\n".join(f"Problem in {p['in']}: {p['problem']}" for p in self._problems.all()), errors="backslashreplace")
            self._logs.say("recovery mode is turned on")
            self._restart()
        return change

    def leave(self) -> bool:
        change = self.on
        if change:
            self._file.unlink(missing_ok=True)
            self._logs.say("recovery mode is turned off")
            self._restart()
        return change
