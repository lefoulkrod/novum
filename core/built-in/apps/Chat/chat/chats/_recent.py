import threading
from pathlib import Path
from typing import Any

from chat.files import read_lines

type Mark = tuple[int, int] | None


def mark(path: Path) -> Mark:
    """It is another one as soon as the file changes. None is no file."""
    try:
        now = path.stat()
    except FileNotFoundError:
        return None
    return now.st_mtime_ns, now.st_size


class Recent:
    """The files that were read last, so that one that is asked for every second is only read again when it changed."""

    def __init__(self, most: int) -> None:
        self._most, self._lock = most, threading.Lock()
        self._read: dict[Path, tuple[Mark, list[dict[str, Any]], list[int]]] = {}

    def lines(self, path: Path, key: str) -> list[dict[str, Any]]:
        """Those that are objects with that key. Do not change what is in them, because whoever asks next gets the same ones."""
        return [line for line in self._now(path)[1] if key in line]

    def broken(self, path: Path) -> list[int]:
        """The numbers of the lines that are no objects."""
        return self._now(path)[2]

    def _now(self, path: Path) -> tuple[Mark, list[dict[str, Any]], list[int]]:
        now = mark(path)
        with self._lock:
            known = self._read.pop(path, None)
            if not known or known[0] != now:
                known = now, *read_lines(path)
            self._read[path] = known        # it is the latest one now
            if len(self._read) > self._most:
                del self._read[next(iter(self._read))]
        return known
