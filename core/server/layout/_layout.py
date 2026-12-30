import json
import threading
from pathlib import Path
from typing import Any

from server.apps import Apps
from server.files import write_json, write_text

from ._scheme import with_scheme


class Layout:
    """Where each view is on the page. The user changes it by dragging, the agent by editing the file."""

    def __init__(self, file: Path, style: Path, look: Path, first: Path, apps: Apps) -> None:
        """style is a file with how the page looks, if the agent wants that different. look says which look is picked, for Looks. first is the layout that novum starts with."""
        self.file, self.style, self._look, self._first, self._apps = file, style, look, first, apps
        self._lock = threading.Lock()
        self._put_aside: dict[Path, Path] = {}    # file -> where the last reset moved it

    def create(self) -> None:
        """Write the file if there is none, so that the agent has something to edit."""
        if not self.file.exists():
            write_json(self.file, self.first())

    def read(self) -> tuple[dict[str, Any] | None, str, str | None]:
        """The layout, which version of the file it is, and what is wrong with the file. The page stays as it was while something is."""
        version = ""
        try:
            version = str(self.file.stat().st_mtime_ns)
            if not self.file.is_file():     # to read a pipe never ends
                raise OSError("it is not a file")
            value = json.loads(self.file.read_text())
            json.dumps(value, allow_nan=False)      # a browser cannot read NaN
            wrong = _mistake(value)
        except FileNotFoundError:
            return self.first(), "", None
        except (OSError, ValueError, RecursionError) as e:
            wrong = f"it cannot be read: {e}"
        return (None, version, wrong) if wrong else (value, version, None)

    def save(self, value: Any, version: str | None) -> str | None:
        """Save it, unless the file changed since the page read it. The agent may have just written it."""
        with self._lock:
            if not isinstance(value, dict) or self.read()[1] != version:
                return None
            write_json(self.file, value)
            return self.read()[1]

    def reset(self) -> str:
        """Back to the first layout and look. The agent's files are moved aside, not deleted."""
        with self._lock:
            self._put_aside.clear()
            for file in (self.file, self.style, self._look):
                if file.exists():
                    old = file.with_name(f"{file.stem}.old{file.suffix}")
                    file.replace(old)
                    self._put_aside[file] = old
            write_json(self.file, self.first())
            return self.read()[1]

    def undo_reset(self) -> str | None:
        with self._lock:
            if not self._put_aside:
                return None
            for file, old in self._put_aside.items():
                if old.exists() and (file == self.file or not file.exists()):
                    old.replace(file)
            self._put_aside.clear()
            return self.read()[1]

    def set_scheme(self, scheme: str | None) -> bool:
        """Light, dark, or as each screen is. It is a setting in the style, and the rest of that stays as the agent wrote it."""
        with self._lock:
            if self.style.exists() and not self.style.is_file():
                return False
            try:
                old = self.style.read_text() if self.style.is_file() else ""
                new = with_scheme(old, scheme)
                if new.strip():
                    write_text(self.style, new)
                else:
                    self.style.unlink(missing_ok=True)
            except (OSError, ValueError):       # it is not text
                return False
            return True

    def first(self) -> dict[str, Any]:
        """The layout that novum comes with. The agent's other views are closed, not deleted."""
        first: dict[str, Any] = json.loads(self._first.read_text())
        return {**first, "closed": [v["name"] for v in self._apps.views() if not v["built_in"]]}


def _mistake(value: Any) -> str | None:
    """What is wrong with a layout, if anything. Extra keys are fine."""
    spaces = value.get("spaces") if isinstance(value, dict) else None
    if not isinstance(spaces, list) or not spaces:
        return "it needs spaces, a list with at least one"
    if not _texts(names := [s.get("name") if isinstance(s, dict) else None for s in spaces]) or not all(names) or len(set(names)) < len(names):
        return "each space needs a name of its own"
    if not _texts(value.get("closed", [])):
        return "closed must be a list of names"
    if value.get("header", "whole") not in ("whole", "thin"):
        return 'header must be "whole" or "thin"'
    return next((f"in the space {s['name']}, {m}" for s in spaces if (m := _mistake_in_space(s))), None)


def _mistake_in_space(value: dict[str, Any]) -> str | None:
    if not ("docked" in value or "windows" in value):
        return "there is no docked and no windows"
    windows = value.get("windows", [])
    if not isinstance(windows, list) or not all(isinstance(w, dict) and "tabs" in w for w in windows):
        return "windows must be a list, and each window needs tabs"
    if not isinstance(value.get("fill") or "", str):
        return "fill must be the name of a view"
    return next((m for m in map(_mistake_in, [*windows, *([value["docked"]] if value.get("docked") else [])]) if m), None)


def _mistake_in(part: Any) -> str | None:
    if not isinstance(part, dict) or sum(k in part for k in ("tabs", "row", "column")) != 1:
        return f"each part needs one of tabs, row or column, and this has not: {json.dumps(part)[:200]}"
    for key in ("size", "left", "top", "width", "height"):
        if not isinstance(part.get(key, 1), int | float) or (key == "size" and part.get(key, 1) <= 0):
            return f"{key} must be a number{' above 0' if key == 'size' else ''}, and this is not: {json.dumps(part[key])[:200]}"
    if "tabs" in part:
        return None if _texts(part["tabs"]) else f"tabs must be a list of names, and this is not: {json.dumps(part['tabs'])[:200]}"
    inner = part.get("row", part.get("column"))
    return next((m for m in map(_mistake_in, inner) if m), None) if isinstance(inner, list) else "a row or column must be a list of parts"


def _texts(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)
