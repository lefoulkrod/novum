import json
import os
import time
from pathlib import Path
from typing import Any


def _hand_over(path: Path) -> None:
    """Give a new file or folder to whoever owns the folder it is in. The core runs as root, and what it makes among the agent's files must be the agent's."""
    owner = path.parent.stat()
    os.chown(path, owner.st_uid, owner.st_gid, follow_symlinks=False)


def make_folder(folder: Path) -> None:
    """With those above it."""
    if not folder.is_dir():
        make_folder(folder.parent)
        folder.mkdir(exist_ok=True)
        _hand_over(folder)


def write_json(file: Path, value: Any) -> None:
    write_text(file, json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def write_text(file: Path, text: str) -> None:
    new = file.with_name(f".{file.name}.{time.time_ns()}")      # so that nobody reads half a file
    new.write_text(text, errors="backslashreplace")      # the name of a file can have bytes that are no text
    _hand_over(new)
    new.replace(file)
