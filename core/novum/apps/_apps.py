import html
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ._tools import Tools


@dataclass(frozen=True)
class App:
    name: str
    folder: Path
    data: Path          # where it keeps what it saves
    own: bool           # novum came with it. The agent can have changed it since


class Apps:
    """Folders. Each has views, which are windows on the page, or a program called start that keeps running, or both. What it saves is in data."""

    def __init__(self, folder: Path, tools: Tools, originals: Path, data: Path | None = None) -> None:
        """originals has the apps that novum came with. In recovery mode it is also the folder that is used. It cannot be changed, so data is
        then where the apps keep theirs. A view may also run the tools."""
        self._folder, self._tools, self._originals, self._data = folder, tools, originals, data
        self.locked = folder == originals       # the agent cannot have changed them

    def all(self) -> dict[str, App]:
        found = {}
        for d in sorted(self._folder.glob("[!.]*")):
            try:
                if d.is_dir():
                    found[d.name] = App(d.name, d, self._data / d.name if self._data else d / "data", (self._originals / d.name).is_dir())
            except OSError:
                pass
        return found

    def views(self) -> list[dict[str, Any]]:
        """Every view, those of novum's own apps first. An app with nothing to run or show is in it too, as a problem."""
        found = []
        for app in sorted(self.all().values(), key=lambda a: not a.own):
            try:
                found += _views(app)
            except OSError as e:
                found.append(_view(app, app.name, "", problem=str(e)))
        return found

    def program(self, app: App, name: str) -> Path | None:
        """The file of a program that a view may run: one in its app's folder or a tool. Links to other places do not count."""
        folder, tools = app.folder.resolve(), self._tools.folder.resolve()
        if folder.parent != app.folder.parent.resolve() or any(p[:1] in ("", ".") for p in name.split("/")):
            return None
        for base in (folder, tools):
            file = (base / name).resolve()
            if base == tools and file.is_dir():
                file = (file / "run").resolve()
            if file.is_file() and os.access(file, os.X_OK) and (file.is_relative_to(folder) or file.is_relative_to(tools)):
                return file
        return None


def _views(app: App) -> list[dict[str, Any]]:
    pages = [p for p in sorted((app.folder / "views").glob("[!.]*.html")) if p.is_file()]
    found = [_view(app, f"{app.name}/{p.stem}", f"views/{p.name}", title=_title(p), changed=_changed(app.folder, [o for o in pages if o != p])) for p in pages]
    if (app.folder / "url").is_file():
        url = (app.folder / "url").read_text(errors="replace").strip()
        wrong = None if re.match(r"https?://\S+$", url) else "the file url must hold one address that starts with http"
        found.append(_view(app, app.name, "", url=url, problem=wrong, changed=_changed(app.folder, pages)))
    elif (app.folder / "index.html").is_file():
        found.append(_view(app, app.name, "", changed=_changed(app.folder, pages)))
    elif not pages and not (app.folder / "start").exists():
        found.append(_view(app, app.name, "", problem="it needs an index.html, a folder called views with pages in it, or a program called start"))
    return found


def _view(app: App, name: str, page: str, title: str | None = None, url: str | None = None, problem: str | None = None, changed: str = "0") -> dict[str, Any]:
    return {"name": name, "app": app.name, "page": page, "title": title or name, "own": app.own, "url": url, "problem": problem, "changed": changed}


def _title(page: Path) -> str | None:
    with page.open("rb") as f:
        found = re.search(r"<title>\s*(.*?)\s*</title>", f.read(2000).decode(errors="replace"), re.S | re.I)
    return html.unescape(found[1])[:60] if found else None


def _changed(folder: Path, others: list[Path]) -> str:
    """When the pages and programs of a view last changed. Those in others are only for the app's other views. Data and other files do not count. A
    view follows data itself, and its own program can write files all the time, so loading the view again for that could go on forever."""
    last = 0
    for at, folders, files in os.walk(folder):
        folders[:] = [f for f in folders if f[0] not in "._" and f != "node_modules" and not (f == "data" and Path(at) == folder)]
        for f in files:
            if f[0] != "." and Path(at, f) not in others:
                try:
                    info = os.stat(os.path.join(at, f))
                    if f == "url" or info.st_mode & 0o111 or f.endswith((".html", ".js", ".mjs", ".css", ".py", ".sh")):
                        last = max(last, info.st_mtime_ns)
                except OSError:
                    pass
    return str(last)
