import threading
import time
from typing import Any


def stop_note() -> dict[str, Any]:
    """What the chat has where the user pressed stop. After it, there is nothing to go on with."""
    return {"role": "system", "content": "The user pressed stop here.", "from": {"app": "Chat"}, "for": "model", "event": "stopped"}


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
        self._calls: list[tuple[str, list[str]]] = []       # the tools that it calls in there, each with what it wrote for that
        self._again = ""        # why the model has to be asked again, while that waits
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

    def begin(self, at: int | None, again: str = "") -> None:
        """The model starts its next message from nothing, or with None is done with it. again is why, if it waits until it can ask again."""
        with self._news:
            self._at, self._again, self._parts, self._calls = at, again, {"thinking": [], "text": []}, []
        self.changed()

    def add(self, kind: str, piece: str) -> None:
        """A piece of the thinking or the text, the name of a tool that it calls, or a piece of what it writes for that one."""
        with self._news:
            if kind == "calling":
                self._calls.append((piece, []))
            elif kind != "arguments":
                self._parts[kind].append(piece)
            elif self._calls:
                self._calls[-1][1].append(piece)
        self.changed()

    def draft(self) -> dict[str, Any] | None:
        """What the model wrote of its next message so far: {"at": which message of the chat it will be, "thinking", "text", "calls", "again"}. It is not
        saved. calls are the tools that it calls, as {"name", "arguments"}, where arguments is the text of an object that may not be whole yet."""
        with self._news:
            return None if self._at is None else {"at": self._at, **{k: "".join(v) for k, v in self._parts.items()},
                                                  "calls": [{"name": name, "arguments": "".join(text)} for name, text in self._calls], "again": self._again}
