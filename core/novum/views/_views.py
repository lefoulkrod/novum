import os
import re
from pathlib import Path
from typing import Any


class Views:
    """Folders. Each is a tab or a window in the page."""

    def __init__(self, folder: Path, own: Path, tools: Path) -> None:
        """folder has the agent's views, own has the core's. A view may also run the programs in tools."""
        self.folder, self.own, self._tools = folder, own, tools

    def list(self) -> list[dict[str, Any]]:
        found = [{"name": d.name, "own": True, "url": None, "problem": None, "changed": _changed(d)} for d in sorted(self.own.iterdir())]
        taken = {v["name"] for v in found} | {"api"}
        for d in sorted(self.folder.glob("[!.]*")):
            try:
                if not d.is_dir():
                    continue
                url, wrong = None, None
                if d.name in taken:
                    wrong = "the core uses this name, pick another"
                elif (d / "url").is_file():
                    url = (d / "url").read_text(errors="replace").strip()
                    if not re.match(r"https?://\S+$", url):
                        wrong = "the file url must hold one address that starts with http"
                elif not (d / "index.html").is_file():
                    wrong = "it needs an index.html, or a file called url"
                found.append({"name": d.name, "own": False, "url": url, "problem": wrong, "changed": _changed(d)})
            except OSError:
                pass
        return found

    def program(self, view: str, name: str) -> Path | None:
        """The file of a program that a view may run: one in its own folder or a tool. Links to other places do not count."""
        folder, tools = (self.folder / view).resolve(), self._tools.resolve()
        if folder.parent != self.folder.resolve() or not folder.is_dir() or any(p[:1] in ("", ".") for p in name.split("/")):
            return None
        for base in (folder, tools):
            file = (base / name).resolve()
            if file.is_file() and os.access(file, os.X_OK) and (file.is_relative_to(folder) or file.is_relative_to(tools)):
                return file
        return None


def _changed(folder: Path) -> str:
    """When a view's pages and programs last changed. Other files do not count. They can be data, which a view follows
    itself, or something its own program writes, and loading the view again for that could go on forever."""
    last = 0
    for at, folders, files in os.walk(folder):
        folders[:] = [f for f in folders if f[0] not in "._" and f != "node_modules"]
        for f in files:
            if f[0] != ".":
                try:
                    info = os.stat(os.path.join(at, f))
                    if f == "url" or info.st_mode & 0o111 or f.endswith((".html", ".js", ".mjs", ".css", ".py", ".sh")):
                        last = max(last, info.st_mtime_ns)
                except OSError:
                    pass
    return str(last)
