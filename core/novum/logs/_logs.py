import contextlib
import re
import sys
import time
from pathlib import Path

MOST = 1_000_000    # bytes in one log. Then only the newest half is kept


class Logs:
    """One folder with every log. novum.log has what happens to novum: each problem, when it begins and when it is gone. What an app or an install
    prints is in a log of its own."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        folder.mkdir(parents=True, exist_ok=True)

    def say(self, text: str) -> None:
        """Add to novum.log. start.sh does that with all that the core prints, so that a crash is in it too."""
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text.strip()}".replace("\n", "\n    ")
        with contextlib.suppress(OSError):
            sys.stdout.buffer.write(line.encode(errors="replace") + b"\n")
            sys.stdout.buffer.flush()

    def of_app(self, name: str) -> Path:
        return self._folder / f"{_free(name)}.log"

    def of_install(self, name: str) -> Path:
        """name is apps/<name> or tools/<name>."""
        kind, _, own = name.partition("/")
        return self._folder / f"{_free(own)}{'-tool' if kind == 'tools' else ''}-install.log"

    def cut(self) -> None:
        """Keep the newest half of a log that is too long. The file stays the same one, because what writes to it has it open. It must have it
        open to append, or it would go on at its old place."""
        for file in self._folder.glob("*.log"):
            with contextlib.suppress(OSError):
                if file.stat().st_size > MOST:
                    with file.open("r+b") as f:
                        f.seek(-MOST // 2, 2)
                        rest = f.read()
                        f.seek(0)
                        f.write(rest.partition(b"\n")[2] or rest)      # from the start of a line
                        f.truncate()


def _free(name: str) -> str:
    """A name that ends like one of the other logs gets a _ more, so that no two share a file."""
    return f"{name}_" if re.fullmatch(r"(novum|.*-(install|tool))_*", name, re.S) else name
