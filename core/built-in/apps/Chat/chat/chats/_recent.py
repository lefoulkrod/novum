import threading
from pathlib import Path
from typing import Any, NamedTuple

from chat.files import read_lines

from ._message import mistake

type Mark = tuple[int, int] | None


def mark(path: Path) -> Mark:
    """It is another one as soon as the file changes. None is no file."""
    try:
        now = path.stat()
    except FileNotFoundError:
        return None
    return now.st_mtime_ns, now.st_size


class File(NamedTuple):
    """What is in the file of a chat. Do not change it, because whoever asks next gets the same one."""
    messages: list[dict[str, Any]]
    start: dict[str, Any]       # where a side chat goes on from. Any other has nothing here
    broken: list[int]           # the numbers of the lines that are no objects
    wrong: str | None           # what would stop the agent from using the messages


class Recent:
    """The files that were read last, so that one that is asked for every second is only read and checked again when it changed."""

    def __init__(self, most: int) -> None:
        self._most, self._lock = most, threading.Lock()
        self._read: dict[Path, tuple[Mark, File]] = {}

    def read(self, path: Path) -> File:
        now = mark(path)
        with self._lock:
            known = self._read.pop(path, None)
            if not known or known[0] != now:
                known = now, _read(path)
            self._read[path] = known        # it is the latest one now
            if len(self._read) > self._most:
                del self._read[next(iter(self._read))]
        return known[1]


def _read(path: Path) -> File:
    lines, broken = read_lines(path)
    messages, start = [line for line in lines if "role" in line], next((line for line in lines if "side_of" in line), {})
    return File(messages, start if isinstance(start.get("side_of"), str) and isinstance(start.get("until"), int | float) else {},
                broken, next((w for w in map(mistake, messages) if w), None))
