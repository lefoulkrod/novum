import json
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from chat.programs import Programs


class Problems:
    """Novum keeps the list, and its command log changes it."""

    def __init__(self, log: Path, file: Path, programs: Programs, own: Mapping[str, str]) -> None:
        """log is that command, and file has the list. own is the environment that says which app this is."""
        self._log, self._file, self._programs, self._own = log, file, programs, own
        self._lock = threading.Lock()
        self._open: dict[str, tuple[str, str]] = {}     # what -> what is wrong with it, and the id of that

    def now(self) -> list[dict[str, Any]]:
        """All that is wrong, as [{"id", "in", "problem"}]."""
        try:
            return list(json.loads(self._file.read_text()))
        except (OSError, ValueError, TypeError) as e:
            return [{"id": 0, "in": str(self._file), "problem": f"it cannot be read: {e}"}]

    def set(self, what: str, wrong: str | None) -> None:
        """What is wrong with something of Chat, or None. It can be called all the time, because it does something only when that changed."""
        if what not in self._open and not wrong:
            return
        with self._lock:
            before, number = self._open.get(what, (None, ""))
            if before == wrong and (not wrong or any(str(p["id"]) == number for p in self.now())):      # the agent can have closed it too early
                return
            if self._open.pop(what, None):
                self._run("--fixed", number)
            if wrong:
                self._open[what] = wrong, self._run("--problem", f"{what}: {wrong}")

    def _run(self, *args: str) -> str:
        """What it prints. If novum does not answer, that is nothing, and it is tried again the next time."""
        try:
            return self._programs.run([self._log, *args], "", **self._own).stdout.decode(errors="replace").strip()
        except OSError:
            return ""
