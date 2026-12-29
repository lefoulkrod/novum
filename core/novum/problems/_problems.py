import threading
from pathlib import Path

from novum.files import write_json
from novum.logs import Logs

MOST = 2000         # characters of one problem


class Problems:
    """The core does not know who should hear of a problem, so it writes them down: {what: what is wrong with it}. An app such as Chat reads
    the file. A problem is gone from it once it is repaired."""

    def __init__(self, file: Path, logs: Logs) -> None:
        self._file, self._logs = file, logs
        self._lock = threading.Lock()
        self._now: dict[str, str] = {}
        write_json(file, self._now)

    def set(self, what: str, wrong: str | None) -> None:
        """None if there is nothing wrong with it."""
        wrong = wrong and wrong[:MOST]
        with self._lock:
            if self._now.get(what) == wrong:
                return
            if wrong:
                self._now[what] = wrong
            else:
                del self._now[what]
            write_json(self._file, self._now)
            self._logs.say(f"problem: {what}: {wrong}" if wrong else f"problem gone: {what}")

    def all(self) -> dict[str, str]:
        with self._lock:
            return dict(self._now)
