import json
import time
from pathlib import Path
from typing import Any


def write_json(file: Path, value: Any) -> None:
    new = file.with_name(f".{file.name}.{time.time_ns()}")      # so that nobody reads half a file
    new.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    new.replace(file)


def tail(path: Path, n: int = 800) -> str:
    return path.read_text(errors="replace")[-n:].strip() if path.exists() else ""
