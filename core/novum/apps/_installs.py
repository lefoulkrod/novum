import json
import time
from pathlib import Path
from typing import Any

from novum.files import tail, write_json
from novum.logs import Logs
from novum.problems import Problems
from novum.programs import Programs

from ._apps import App, Apps
from ._tools import Tools

SLOW = 600          # seconds after which the agent is told that one still runs


class Installs:
    """Runs the program called install in the folder of an app or a tool. It runs when this container has not run it yet, and when it changed. One
    that fails runs again only then. Only one runs at a time, because most package managers want that. Nothing waits for it but the app itself."""

    def __init__(self, apps: Apps, tools: Tools, run: Path, programs: Programs, problems: Problems, logs: Logs) -> None:
        """run is a folder that is new when the container is. It gets a note of which are done."""
        self._apps, self._tools, self._programs, self._problems, self._logs = apps, tools, programs, problems, logs
        self._note, self._pid = run / "done.json", run / "pid"
        self._tried: dict[str, str] = {}                    # "apps/<name>" or "tools/<name>" -> the version that was started last
        self._now: dict[str, Any] | None = None             # the one that runs: {"name", "version", "proc", "began"}
        run.mkdir(parents=True, exist_ok=True)
        try:
            self._done: dict[str, str] = dict(json.loads(self._note.read_text()))
        except (OSError, ValueError, TypeError):
            self._done = {}

    def done(self, app: App) -> str | None:
        """Which version of its install is done. It is "" if the app has none, and None if it has to wait."""
        try:
            version = _version(app.folder / "install")
        except OSError:
            return ""
        return version if self._apps.locked or self._done.get(f"apps/{app.name}") == version else None

    def running(self) -> str | None:
        return self._now["name"] if self._now else None

    def look(self) -> None:
        """Start the next one, and see how the one that runs is doing. It never waits."""
        if self._apps.locked:
            return
        found = {}
        for name, folder in [*((f"apps/{a.name}", a.folder) for a in sorted(self._apps.all().values(), key=lambda a: not a.own)), *((f"tools/{f.name}", f) for f in self._tools.folders())]:
            try:
                found[name] = (folder / "install", _version(folder / "install"))
            except OSError:
                pass
        for name in [n for n, version in self._tried.items() if n not in found or found[n][1] != version]:      # it is gone, or changed
            del self._tried[name]
            self._problems.set(f"{name}/install", None)
        if self._now:
            self._watch(self._now)
        elif not self._left_over():
            for name, (script, version) in found.items():
                # One that was just written may not be complete yet
                if version not in (self._done.get(name), self._tried.get(name)) and not 0 <= time.time() - int(version) / 1e9 < 2:
                    return self._start(name, script, version)

    def _start(self, name: str, script: Path, version: str) -> None:
        self._tried[name] = version
        try:
            file = self._logs.of_install(name)
            file.unlink(missing_ok=True)
            with file.open("ab") as log:
                proc = self._programs.start([script], script.parent, log, log, NOVUM_INSTALL=name)
        except OSError as e:
            return self._failed(name, version, str(e))
        self._now = {"name": name, "version": version, "proc": proc, "began": time.time()}
        self._pid.write_text(str(proc.pid))

    def _watch(self, now: dict[str, Any]) -> None:
        name, code, log = now["name"], now["proc"].poll(), self._logs.of_install(now["name"])
        if code is None:
            if time.time() - now["began"] > SLOW and name in self._tried:
                self._problems.set(f"{name}/install", f"it still runs after {SLOW // 60} minutes, and the others wait for it. Its pid is {now['proc'].pid}, and it prints in {log}")
            return
        self._now = None
        self._pid.unlink(missing_ok=True)
        with log.open("a") as f:
            f.write(f"\n[exit code {code}]\n")
        if code:
            return self._failed(name, now["version"], f"ended with exit code {code}. All it printed is in {log}. The end of it: {tail(log)}")
        self._done[name] = now["version"]
        write_json(self._note, self._done)
        self._problems.set(f"{name}/install", None)

    def _failed(self, name: str, version: str, why: str) -> None:
        if self._tried.get(name) == version:        # else it changed meanwhile, and runs again at once
            self._problems.set(f"{name}/install", f"it runs again when it changes, or after `touch`. {why}")

    def _left_over(self) -> bool:
        """If one still runs from before the core restarted. To end it could leave a package half installed."""
        try:
            return b"NOVUM_INSTALL=" in Path(f"/proc/{int(self._pid.read_text())}/environ").read_bytes()
        except (OSError, ValueError):
            return False


def _version(script: Path) -> str:
    return str(script.stat().st_ctime_ns)
