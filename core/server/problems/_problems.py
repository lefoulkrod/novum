import itertools
import threading
from dataclasses import dataclass
from pathlib import Path

from server.files import write_json
from server.logs import Logs

MOST = 2000         # characters of one problem

type Key = tuple[bool, str | None, str]      # if the core found it, the app that reported it, and what it is in or else its text


@dataclass
class _Problem:
    id: int
    place: str      # what it is in, such as apps/Weather
    text: str


class Problems:
    """What is wrong now. The core does not know who should hear of it, so it writes it down: [{"id", "in", "problem"}]. An app such as Chat reads
    the file. A problem is gone from it once it is repaired. The core finds some itself, and the others are reported with the command log."""

    def __init__(self, file: Path, logs: Logs) -> None:
        self._file, self._logs = file, logs
        self._lock, self._ids = threading.Lock(), itertools.count(1)
        self._now: dict[Key, _Problem] = {}
        self._save()

    def set(self, place: str, wrong: str | None, most: int | None = MOST) -> None:
        """What the core found there. None if there is nothing wrong with it. When it changes, it is still the same problem."""
        key = (True, None, place)
        with self._lock:
            if wrong:
                self._begin(key, place, wrong[:most])
            elif key in self._now:
                self._end(key)

    def report(self, app: str | None, wrong: str) -> int:
        """What an app found, or a program of no app. Gives the id, which stays the same while it is open."""
        wrong = wrong[:MOST]
        with self._lock:
            return self._begin((False, app, wrong), f"apps/{app}" if app else "agent", wrong)

    def fix(self, number: int) -> bool:
        """Take one off the list. False if it is not on it."""
        with self._lock:
            key = next((k for k, p in self._now.items() if p.id == number), None)
            if key:
                self._end(key)
            return key is not None

    def forget(self, app: str) -> None:
        """What an app reported. It starts again, and then reports what is still wrong."""
        with self._lock:
            old = [k for k in self._now if k[:2] == (False, app)]
            for key in old:
                del self._now[key]
            if old:
                self._save()

    def all(self) -> list[dict[str, int | str]]:
        with self._lock:
            return self._all()

    def _all(self) -> list[dict[str, int | str]]:
        return [{"id": p.id, "in": p.place, "problem": p.text} for p in self._now.values()]

    def _begin(self, key: Key, place: str, text: str) -> int:
        old = self._now.get(key)
        if old and old.text == text:
            return old.id
        new = self._now[key] = _Problem(old.id if old else next(self._ids), place, text)
        self._save()
        self._log(key, f"PROBLEM {new.id} in {place}: {text}")
        return new.id

    def _end(self, key: Key) -> None:
        old = self._now.pop(key)
        self._save()
        self._log(key, f"FIXED {old.id} in {old.place}")

    def _save(self) -> None:
        write_json(self._file, self._all())

    def _log(self, key: Key, text: str) -> None:
        """Where whoever found it logs."""
        by_core, app, _ = key
        if by_core:
            self._logs.say(text)
        else:
            self._logs.write(app, text)
