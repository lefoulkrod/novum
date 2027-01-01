import html
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from server.files import write_text
from server.watch import Watch


@dataclass(frozen=True)
class App:
    name: str
    folder: Path
    data: Path          # where it keeps what it saves
    built_in: bool      # novum came with one of this name. It can still be the agent's own version that runs


class Apps:
    """Folders. Each has views, which are windows on the page, or a program called start that keeps running, or both. What it saves is in data."""

    def __init__(self, built_in: Path, own: Path, fixed: Path, switch: Path, tools: list[Path], watch: Watch) -> None:
        """built_in has the apps that novum comes with, and own those of the agent. One in own runs instead of a built-in one with its name, but not
        instead of fixed, which is one app. While the file switch is there, none of them runs instead of a built-in one. tools are folders of programs that a view may run too, and the first that has one counts."""
        self._built_in, self._own, self._fixed, self._switch, self._tools = built_in, own, fixed, switch, tools
        self._watch = watch
        self._lock = threading.Lock()
        self._seen: tuple[int, list[dict[str, Any]]] = (-1, [])     # the views, and the count of the watch when they were looked at
        for folder in (built_in, own):
            watch.add(folder)

    def data(self, name: str) -> Path:
        """Where the app with that name keeps what it saves, also one that is built in."""
        return self._own / name / "data"

    def all(self) -> dict[str, App]:
        found: dict[str, App] = {}
        off = self.versions() if self.only_built_in() else {}
        for folder in (self._built_in, self._own):
            for d in sorted(folder.glob("[!.]*")):
                try:
                    if d.is_dir() and (d.name not in found or (_is_version(d) and d.name not in off)):
                        found[d.name] = App(d.name, d, self.data(d.name), (self._built_in / d.name).is_dir())
                except OSError:
                    pass
        name = self._fixed.name
        found[name] = App(name, self._fixed, self.data(name), built_in=True)
        return found

    def versions(self) -> dict[str, str]:
        """The built-in apps that the agent has its own version of, and what the user calls the built-in ones."""
        pages = {d.name: d / "views" / "main.html" for d in sorted(self._built_in.glob("[!.]*")) if _is_version(self._own / d.name)}
        return {name: (page.is_file() and _title(page)) or name for name, page in pages.items()}

    def only_built_in(self) -> bool:
        """If the built-in apps run, and not the agent's own versions of them."""
        return self._switch.exists()

    def use_only_built_in(self, yes: bool) -> None:
        """The agent's own versions stay where they are, so that the user can go back to them."""
        if yes:
            write_text(self._switch, "")
        else:
            self._switch.unlink(missing_ok=True)

    def views(self) -> list[dict[str, Any]]:
        """Every view, those of novum's own apps first. An app with nothing to run or show is in it too, as a problem. It looks at their files only
        when something changed."""
        with self._lock:
            count = self._watch.count()
            if count != self._seen[0]:
                self._seen = (count, self._look())
            return self._seen[1]

    def _look(self) -> list[dict[str, Any]]:
        for folder in self._own.glob("[!.]*") if self._own else []:
            self._watch.add(folder)     # also one that is not an app yet, or only has what a built-in one saved
        found = []
        for app in sorted(self.all().values(), key=lambda a: not a.built_in):
            try:
                found += _views(app, self._watch)
            except OSError as e:
                found.append(_view(app, app.name, "", problem=str(e)))
        return found

    def program(self, app: App, name: str) -> Path | None:
        """The file of a program that a view may run: one in its app's folder or a tool. Links to other places do not count."""
        folder, tools = app.folder.resolve(), [t.resolve() for t in self._tools]
        if folder.parent != app.folder.parent.resolve() or any(p[:1] in ("", ".") for p in name.split("/")):
            return None
        for base in (folder, *tools):
            file = (base / name).resolve()
            if file.is_file() and os.access(file, os.X_OK) and any(file.is_relative_to(place) for place in (folder, *tools)):
                return file
        return None


def _is_version(folder: Path) -> bool:
    """If a folder of the agent's is its own version of a built-in app. It is not when it only has what the built-in one saved."""
    return (folder / "start").exists() or (folder / "views").exists()


def _views(app: App, watch: Watch) -> list[dict[str, Any]]:
    watch.add(app.folder)
    watch.add(app.folder / "views")
    pages = [p for p in sorted((app.folder / "views").glob("[!.]*.html")) if p.is_file()]
    found = [_view(app, f"{app.name}/{p.stem}", f"views/{p.name}", title=_title(p), changed=_changed(app.folder, [o for o in pages if o != p], watch)) for p in pages]
    if not pages and not (app.folder / "start").exists():
        found.append(_view(app, app.name, "", problem="it needs a folder called views with pages in it, such as views/main.html, or a program called start"))
    return found


def _view(app: App, name: str, page: str, title: str | None = None, problem: str | None = None, changed: str = "0") -> dict[str, Any]:
    return {"name": name, "app": app.name, "page": page, "title": title or name, "built_in": app.built_in, "problem": problem, "changed": changed}


def _title(page: Path) -> str | None:
    with page.open("rb") as f:
        found = re.search(r"<title>\s*(.*?)\s*</title>", f.read(2000).decode(errors="replace"), re.S | re.I)
    return html.unescape(found[1])[:60] if found else None


def _changed(folder: Path, others: list[Path], watch: Watch) -> str:
    """When the pages and programs of a view last changed. Those in others are only for the app's other views. Data and other files do not count. A
    view follows data itself, and its own program can write files all the time, so loading the view again for that could go on forever."""
    last = 0
    for at, folders, files in os.walk(folder):
        folders[:] = [f for f in folders if f[0] not in "._" and f != "node_modules" and not (f == "data" and Path(at) == folder)]
        for f in folders:
            watch.add(Path(at, f))
        for f in files:
            if f[0] != "." and Path(at, f) not in others:
                try:
                    info = os.stat(os.path.join(at, f))
                    if info.st_mode & 0o111 or f.endswith((".html", ".js", ".mjs", ".css", ".py", ".sh")):
                        last = max(last, info.st_mtime_ns)
                except OSError:
                    pass
    return str(last)
