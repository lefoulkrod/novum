import json
import threading
from pathlib import Path
from typing import Any

from novum.files import write_json

from ._views import Views


class Layout:
    """Where each view is on the page. The user changes it by dragging, the agent by editing the file."""

    def __init__(self, file: Path, style: Path, views: Views) -> None:
        """style is a file with how the page looks, if the agent wants that different."""
        self.file, self.style, self._views = file, style, views
        self._lock = threading.Lock()
        self._put_aside: dict[Path, Path] = {}    # file -> where the last reset moved it
        self._news: list[str] = []

    def create(self) -> None:
        """Write the file if there is none, so that the agent has something to edit."""
        if not self.file.exists():
            write_json(self.file, self.read()[0])

    def read(self) -> tuple[dict[str, Any] | None, str, str | None]:
        """The layout, which version of the file it is, and what is wrong with the file. The page skips parts it does not understand."""
        try:
            version = str(self.file.stat().st_mtime_ns)
            value = json.loads(self.file.read_text())
            json.dumps(value, allow_nan=False)      # a browser cannot read NaN
            wrong = None if isinstance(value, dict) and ("docked" in value or "windows" in value) else "it has no docked and no windows"
        except FileNotFoundError:
            return {**self._first(), "closed": []}, "", None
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
            for file in (self.file, self.style):
                if file.exists():
                    old = file.with_name(f"{file.stem}.old{file.suffix}")
                    file.replace(old)
                    self._put_aside[file] = old
            self._news = [f"The user pressed Reset on the page. These files were moved aside: {', '.join(map(str, self._put_aside.values()))}"]
            write_json(self.file, self._first())
            return self.read()[1]

    def undo_reset(self) -> str | None:
        with self._lock:
            if not self._put_aside:
                return None
            for file, old in self._put_aside.items():
                if old.exists() and (file == self.file or not file.exists()):
                    old.replace(file)
            self._put_aside.clear()
            self._news = []
            return self.read()[1]

    def take_news(self) -> list[str]:
        """What the agent should be told once."""
        with self._lock:
            news, self._news = self._news, []
            return news

    def _first(self) -> dict[str, Any]:
        """The chat and its history. The agent's views are closed, not deleted."""
        return {"docked": {"row": [{"tabs": ["History"], "size": 1}, {"tabs": ["Chat"], "size": 4}]}, "windows": [],
                "closed": [v["name"] for v in self._views.list() if not v["own"]]}
