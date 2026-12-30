import json
import os
from pathlib import Path
from typing import Any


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
