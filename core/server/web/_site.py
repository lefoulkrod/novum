import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from server.apps import Apps, Installs, Runner
from server.layout import Layout, Looks
from server.logs import Logs
from server.problems import Problems
from server.programs import Programs
from server.watch import Watch


@dataclass
class Site:
    """What the servers show and control."""
    folder: Path        # has index.html, the folder windows with the rest of the page, novum.js and novum.css
    release: str        # which version of novum this is
    apps: Apps
    installs: Installs
    runner: Runner
    layout: Layout
    looks: Looks
    programs: Programs
    problems: Problems
    logs: Logs
    repairs: Path       # the file that says what is being repaired. See core/repair
    watch: Watch
    _reported: dict[str, str] = field(default_factory=dict)      # view -> which version of it had an error in the browser
    _wrong: set[str] = field(default_factory=set)                # the views that are a problem now

    def now(self) -> dict[str, Any]:
        """All that the page shows."""
        place, version, wrong = self.layout.read()
        style = str(self.layout.style.stat().st_mtime_ns) if self.layout.style.is_file() else None
        name, file, _ = self.looks.picked()
        look = {"name": name, "picked": self.looks.file.is_file(), "version": f"{name} {file.stat().st_mtime_ns}" if file else None}
        return {"views": self.apps.views(), "layout": place, "first": self.layout.first(), "version": version, "problem": wrong, "style": style, "look": look,
                "release": self.release, "problems": self.problems.all(), "repair": self._repair(),
                "versions": {"names": self.apps.versions(), "off": self.apps.only_built_in()}}

    def use_only_built_in(self, yes: bool) -> None:
        """Run the built-in apps instead of the agent's own versions of them, or those again. What was wrong with the one is not wrong with the other."""
        self.apps.use_only_built_in(yes)
        for name in self.apps.versions():
            self.problems.forget(name)
            self.logs.write(name, "the user switched to the built-in version" if yes else "the user switched back to the agent's own version")

    def _repair(self) -> dict[str, Any] | None:
        """What the box about repairs shows, if there is one now."""
        try:
            box = json.loads(self.repairs.read_text())["box"]
        except (OSError, ValueError, LookupError, TypeError):
            return None
        return box if isinstance(box, dict) else None

    def look(self) -> None:
        """Write down what is wrong with the layout and the views."""
        self.problems.set(str(self.layout.file), self.layout.read()[2])
        self.problems.set(str(self.looks.file), self.looks.picked()[2])
        views = {v["name"]: v for v in self.apps.views()}
        wrong = {name for name, v in views.items() if v["problem"]}
        for name in self._wrong | wrong:
            self.problems.set(f"apps/{name}", views[name]["problem"] if name in wrong else None)
        self._wrong = wrong
        for name, version in list(self._reported.items()):
            if name not in views or views[name]["changed"] != version:      # it is repaired, or gone
                self.report(name, None)

    def report(self, view: str, wrong: str | None) -> None:
        """What went wrong inside a view, in the browser."""
        version = next((v["changed"] for v in self.apps.views() if v["name"] == view), None)
        if wrong and version is not None:
            self._reported[view] = version
        else:
            self._reported.pop(view, None)
            wrong = None
        self.problems.set(f"apps/{view} in the browser", wrong)
