import threading
import time
from typing import Any

STOPPED = "[stopped by the user]"


class Turn:
    """A chat that is working."""

    def __init__(self) -> None:
        self.since = time.time_ns() // 1_000_000        # when it began
        self.stop = False       # the user pressed stop
        self.hurry = False      # the user sent a message
        self.gone = False       # the user deleted the chat, so nothing more is written in it
        self.writing = threading.Lock()     # held while something is written, so that a chat does not come back after it was deleted
        self.mark = 0           # another one after each change, and never the same again
        self._news = threading.Condition()
        self._parts: dict[str, list[str]] = {}      # what the model wrote of its next message so far
        self._at: int | None = None     # which message of the chat that will be. None if the model is not asked now
        self.changed()

    def changed(self) -> None:
        """Wake those who wait for news."""
        with self._news:
            self.mark = max(self.mark + 1, time.time_ns() // 1000)
            self._news.notify_all()

    def wait(self, after: int, most: float) -> None:
        """Until the mark is another one than after, or for that many seconds."""
        with self._news:
            self._news.wait_for(lambda: self.mark != after, most)

    def begin(self, at: int | None) -> None:
        """The model starts its next message from nothing, or with None is done with it."""
        with self._news:
            self._at, self._parts = at, {"thinking": [], "text": []}
        self.changed()

    def add(self, kind: str, piece: str) -> None:
        """A piece of the thinking or the text."""
        with self._news:
            self._parts[kind].append(piece)
        self.changed()

    def draft(self) -> dict[str, Any] | None:
        """What the model wrote of its next message so far: {"at": which message of the chat it will be, "thinking", "text"}. It is not saved."""
        with self._news:
            return None if self._at is None else {"at": self._at, **{k: "".join(v) for k, v in self._parts.items()}}
