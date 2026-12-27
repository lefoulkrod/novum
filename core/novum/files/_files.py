import json
import time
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


def append_line(path: Path, value: dict[str, Any]) -> None:
    text = path.read_text(errors="replace") if path.exists() else ""
    with path.open("a") as f:
        f.write(("\n" if text and not text.endswith("\n") else "") + json.dumps(value) + "\n")


def write_json(file: Path, value: Any) -> None:
    new = file.with_name(f".{file.name}.{time.time_ns()}")      # so that nobody reads half a file
    new.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    new.replace(file)


def tail(path: Path, n: int = 800) -> str:
    return path.read_text(errors="replace")[-n:].strip() if path.exists() else ""
