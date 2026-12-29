import ctypes
import os
import select
import struct
import threading
import time
from pathlib import Path

EVENTS = 0x002 | 0x004 | 0x008 | 0x040 | 0x080 | 0x100 | 0x200      # written, mode or time set, closed after writing, moved away, moved here, made, deleted
HEAD = 16           # bytes before the name in what the system tells. The last four say how long the name is
UNSEEN = 10         # seconds until it counts as a change that nothing was seen, because some is not told: what a link leads to can be in another folder
BLIND = 0.5         # the same when the system does not tell of changes at all


class Watch:
    """Counts the changes in folders. Linux tells of each one (inotify), so nobody has to look at all files again and again to find out. A folder is
    watched without those in it. Files with a name that starts with a dot do not count."""

    def __init__(self) -> None:
        self._system = ctypes.CDLL(None, use_errno=True)
        self._events: int = self._system.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        self._blind = self._events < 0
        self._change = threading.Condition()
        self._count, self._last = 0, time.monotonic()
        if not self._blind:
            threading.Thread(target=self._listen, daemon=True).start()

    def add(self, folder: Path) -> None:
        """Add one before you look what is in it, so that nothing is missed. It does no harm if it is watched already, or is not there."""
        if not self._blind and self._system.inotify_add_watch(self._events, os.fsencode(folder), EVENTS) < 0:
            self._blind = ctypes.get_errno() not in (2, 20)     # not there, or not a folder. Anything else is a limit of the system

    def count(self) -> int:
        """It is another number when something changed, and has all that changed until now."""
        with self._change:
            self._take()
            if time.monotonic() - self._last > (BLIND if self._blind else UNSEEN):
                self._add_one()
            return self._count

    def wait(self, count: int, seconds: float) -> None:
        """Until it is not this number any more."""
        with self._change:
            self._change.wait_for(lambda: self._count != count, seconds)

    def _listen(self) -> None:
        ready = select.poll()
        ready.register(self._events, select.POLLIN)
        while True:
            ready.poll()
            with self._change:
                self._take()

    def _take(self) -> None:
        changed = False
        while True:
            try:
                data = os.read(self._events, 65536)
            except OSError:     # there are no more
                break
            at = 0
            while at < len(data):
                name = at + HEAD
                at = name + struct.unpack_from("I", data, name - 4)[0]
                changed |= data[name:at][:1] != b"."
        if changed:
            self._add_one()

    def _add_one(self) -> None:
        self._count, self._last = self._count + 1, time.monotonic()
        self._change.notify_all()
