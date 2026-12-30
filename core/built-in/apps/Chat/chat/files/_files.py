import json
import os
import threading
from pathlib import Path
from typing import Any

type Mark = tuple[int, int] | None


def mark(path: Path) -> Mark:
    """It is another one as soon as the file changes. None is no file."""
    try:
        now = path.stat()
    except FileNotFoundError:
        return None
    return now.st_mtime_ns, now.st_size


def read_lines(path: Path) -> list[dict[str, Any]]:
    """The lines of a file that are JSON objects."""
    found = []
    for line in path.read_text(errors="replace").splitlines() if path.exists() else []:
        try:
            value = json.loads(line)
            if isinstance(value, dict):
                found.append(value)
        except ValueError:
            pass    # a line the agent broke while editing is skipped
    return found


class Recent:
    """The files that were read last, so that one that is asked for every second is only read again when it changed."""

    def __init__(self, most: int) -> None:
        self._most, self._lock = most, threading.Lock()
        self._read: dict[Path, tuple[Mark, list[dict[str, Any]]]] = {}

    def lines(self, path: Path, key: str) -> list[dict[str, Any]]:
        """Like read_lines. Do not change what is in them, because whoever asks next gets the same ones."""
        now = mark(path)
        with self._lock:
            known = self._read.pop(path, None)
            if not known or known[0] != now:
                known = now, read_lines(path)
            self._read[path] = known        # it is the latest one now
            if len(self._read) > self._most:
                del self._read[next(iter(self._read))]
        return [line for line in known[1] if key in line]


def read_json(path: Path) -> dict[str, Any]:
    """A file with a JSON object. One that is not there, or that the agent broke, has nothing in it."""
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def append_line(path: Path, value: dict[str, Any]) -> None:
    with path.open("ab+") as f:
        if f.seek(0, os.SEEK_END):
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":      # somebody left the last line open
                f.write(b"\n")
        f.write(json.dumps(value).encode() + b"\n")


def tail(path: Path, n: int = 800) -> str:
    return path.read_text(errors="replace")[-n:].strip() if path.exists() else ""
