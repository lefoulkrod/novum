import html
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class App:
    name: str
    folder: Path
    shipped: bool       # it came with novum, so the agent cannot have changed it


class Apps:
    """Folders. Each has views, which are windows on the page, or a program called start that keeps running, or both."""

    def __init__(self, shipped: Path, added: Path | None, tools: Path) -> None:
        """added has the agent's apps. One of those takes the place of a shipped one with the same name. It is None in recovery mode.
        A view may also run the programs in tools."""
        self._shipped, self._added, self._tools = shipped, added, tools

    def all(self) -> dict[str, App]:
        found = {}
        for folder, shipped in ((self._shipped, True), (self._added, False)):
            for d in sorted(folder.glob("[!.]*")) if folder else ():
                try:
                    if d.is_dir():
                        found[d.name] = App(d.name, d, shipped)
                except OSError:
                    pass
        return found

    def views(self) -> list[dict[str, Any]]:
        """Every view, the shipped ones first. An app with nothing to run or show is in it too, as a problem."""
        found = []
        for app in sorted(self.all().values(), key=lambda a: not a.shipped):
            try:
                found += _views(app)
            except OSError as e:
                found.append(_view(app, app.name, "", problem=str(e)))
        return found

    def program(self, app: App, name: str) -> Path | None:
        """The file of a program that a view may run: one in its app's folder or a tool. Links to other places do not count."""
        folder, tools = app.folder.resolve(), self._tools.resolve()
        if folder.parent != app.folder.parent.resolve() or any(p[:1] in ("", ".") for p in name.split("/")):
            return None
        for base in (folder, tools):
            file = (base / name).resolve()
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
    return {"name": name, "app": app.name, "page": page, "title": title or name, "own": app.shipped, "url": url, "problem": problem, "changed": changed}


def _title(page: Path) -> str | None:
    with page.open("rb") as f:
        found = re.search(r"<title>\s*(.*?)\s*</title>", f.read(2000).decode(errors="replace"), re.S | re.I)
    return html.unescape(found[1])[:60] if found else None


def _changed(folder: Path, others: list[Path]) -> str:
    """When the pages and programs of a view last changed. Those in others are only for the app's other views. Other files do not count. They can
    be data, which a view follows itself, or something its own program writes, and loading the view again for that could go on forever."""
    last = 0
    for at, folders, files in os.walk(folder):
        folders[:] = [f for f in folders if f[0] not in "._" and f != "node_modules"]
        for f in files:
            if f[0] != "." and Path(at, f) not in others:
                try:
                    info = os.stat(os.path.join(at, f))
                    if f == "url" or info.st_mode & 0o111 or f.endswith((".html", ".js", ".mjs", ".css", ".py", ".sh")):
                        last = max(last, info.st_mtime_ns)
                except OSError:
                    pass
    return str(last)
