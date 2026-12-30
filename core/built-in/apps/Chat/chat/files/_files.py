import json
from pathlib import Path
from typing import Any


def read_lines(path: Path, key: str) -> list[dict[str, Any]]:
    """The lines of a file that are JSON objects with this key."""
    found = []
    for line in path.read_text(errors="replace").splitlines() if path.exists() else []:
        try:
            value = json.loads(line)
            if isinstance(value, dict) and key in value:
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
    text = path.read_text(errors="replace") if path.exists() else ""
    with path.open("a") as f:
        f.write(("\n" if text and not text.endswith("\n") else "") + json.dumps(value) + "\n")


def tail(path: Path, n: int = 800) -> str:
    return path.read_text(errors="replace")[-n:].strip() if path.exists() else ""
