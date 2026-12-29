import json
import os
import time
from pathlib import Path
from typing import Any


def hand_over(path: Path) -> None:
    """Give a new file or folder to whoever owns the folder it is in. The core runs as root, and what it makes among the agent's files must be the agent's."""
    owner = path.parent.stat()
    os.chown(path, owner.st_uid, owner.st_gid, follow_symlinks=False)


def make_folder(folder: Path) -> None:
    """With those above it."""
    if not folder.is_dir():
        make_folder(folder.parent)
        folder.mkdir(exist_ok=True)
        hand_over(folder)


def write_json(file: Path, value: Any) -> None:
    new = file.with_name(f".{file.name}.{time.time_ns()}")      # so that nobody reads half a file
    new.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", errors="backslashreplace")      # the name of a file can have bytes that are no text
    hand_over(new)
    new.replace(file)


def tail(path: Path, n: int = 800) -> str:
    return path.read_text(errors="replace")[-n:].strip() if path.exists() else ""
