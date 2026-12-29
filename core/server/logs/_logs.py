import contextlib
import os
import re
import sys
import threading
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import IO

MOST = 1_000_000    # bytes in one log. Then only the newest half is kept
LONG = 100_000      # bytes in one line. A longer one goes on in the next
END = 800           # characters of the end of what a program printed


class Printed:
    """What one program prints. It is read as it comes, and goes in a log."""

    def __init__(self, pipe: Path, add: Callable[[list[bytes]], None]) -> None:
        """add() is given complete lines."""
        self._add, self._last = add, b""
        self._file = os.open(pipe, os.O_RDONLY | os.O_NONBLOCK)     # else it waits here when nobody has it open to write
        os.set_blocking(self._file, True)
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def end(self) -> str:
        """The end of it. Ask when the program has ended. What it left running can still print, so this does not wait for that."""
        self._reader.join(1)
        return self._last.decode(errors="replace")[-END:].strip()

    def _read(self) -> None:
        rest = b""      # a line that is not complete yet
        while part := os.read(self._file, 65536):
            self._last = (self._last + part)[-4 * END:]     # no character has more than 4 bytes
            *lines, rest = (rest + part).split(b"\n")
            if len(rest) > LONG:
                lines, rest = [*lines, rest], b""
            self._add(lines)
        self._add([rest] if rest else [])
        os.close(self._file)


class Logs:
    """One folder with every log, and the time before every line. novum.log has what happens to novum. What an app logs and prints is in a log of
    its own, and so is what an install prints. agent.log has what is logged by a program that is not of an app, such as a command of the agent."""

    def __init__(self, folder: Path, pipes: Path) -> None:
        """pipes is a folder for what programs print into. They are files, so that a program that still runs when the core starts again can go on."""
        self._folder, self._pipes, self._lock = folder, pipes, threading.Lock()
        folder.mkdir(parents=True, exist_ok=True)
        pipes.mkdir(parents=True, exist_ok=True)
        for pipe in pipes.iterdir():
            self._read(pipe)

    def say(self, text: str) -> None:
        """Add to novum.log. launcher.sh does that with all that the core prints, so that a crash is in it too."""
        with contextlib.suppress(OSError):
            sys.stdout.buffer.write(b"\n".join(_lines(text)) + b"\n")
            sys.stdout.buffer.flush()

    def write(self, app: str | None, text: str) -> None:
        """Add to the log of an app, or to agent.log."""
        self._add(self.of_app(app) if app else self._folder / "agent.log", _lines(text))

    def of_app(self, name: str) -> Path:
        return self._folder / f"{_free(name)}.log"

    def of_install(self, name: str) -> Path:
        return self._folder / f"{_free(name)}-install.log"

    def begin(self, log: Path) -> tuple[IO[bytes], Printed]:
        """For a program that starts now: where it can print, and what it printed."""
        pipe = self._pipes / log.name
        pipe.unlink(missing_ok=True)
        os.mkfifo(pipe)
        self._add(log, [b"[starting]"])
        to = pipe.open("r+b", buffering=0)      # to read too, so that it can go on without a reader until the core is back
        return to, self._read(pipe)

    def finish(self, log: Path, code: int) -> None:
        self._add(log, [f"[exit code {code}]".encode()])

    def _read(self, pipe: Path) -> Printed:
        return Printed(pipe, partial(self._add, self._folder / pipe.name))

    def _add(self, log: Path, lines: list[bytes]) -> None:
        now = time.strftime("%Y-%m-%d %H:%M:%S ").encode()
        with self._lock, contextlib.suppress(OSError), log.open("ab") as f:
            f.write(b"".join(now + line.rstrip(b"\r") + b"\n" for line in lines))

    def cut(self) -> None:
        """Keep the newest half of a log that is too long. The file stays the same one, because launcher.sh has novum.log open."""
        for file in self._folder.glob("*.log"):
            with self._lock, contextlib.suppress(OSError):
                if file.stat().st_size > MOST:
                    with file.open("r+b") as f:
                        f.seek(-MOST // 2, 2)
                        rest = f.read()
                        f.seek(0)
                        f.write(rest.partition(b"\n")[2] or rest)      # from the start of a line
                        f.truncate()


def _lines(text: str) -> list[bytes]:
    """Those after the first one are moved to the right, to show that they belong to it."""
    return text.strip().replace("\n", "\n    ").encode(errors="replace").split(b"\n")


def _free(name: str) -> str:
    """A name that ends like one of the other logs gets a _ more, so that no two share a file."""
    return f"{name}_" if re.fullmatch(r"(novum|agent|.*-install)_*", name, re.S) else name
