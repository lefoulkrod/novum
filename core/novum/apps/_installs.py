import json
import time
from pathlib import Path
from typing import Any

from novum.files import tail, write_json
from novum.problems import Problems
from novum.programs import Programs

from ._apps import App, Apps
from ._tools import Tools

SLOW = 600          # seconds after which the agent is told that one still runs


class Installs:
    """Runs the program called install in the folder of an app or a tool. It runs when this container has not run it yet, and when it changed. Only
    one runs at a time, because most package managers want that. Nothing waits for it but the app itself."""

    def __init__(self, apps: Apps, tools: Tools, run: Path, programs: Programs, problems: Problems) -> None:
        """run is a folder that is new when the container is. It gets what the programs print, and a note of which are done."""
        self._apps, self._tools, self._programs, self._problems = apps, tools, programs, problems
        self._run, self._note, self._pid = run, run / "done.json", run / "pid"
        self._states: dict[str, dict[str, Any]] = {}        # "apps/<name>" or "tools/<name>" -> {"version", "fails", "next"}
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
        for name in [n for n in self._states if n not in found]:
            del self._states[name]
            self._problems.set(f"{name}/install", None)
        for name, (_, version) in found.items():
            if self._states.get(name, {}).get("version") != version:
                self._states[name] = {"version": version, "fails": 0, "next": 0}
                self._problems.set(f"{name}/install", None)
        if self._now:
            self._watch(self._now)
        elif not self._left_over():
            now = time.time()
            for name, (script, version) in found.items():
                # One that was just written may not be complete yet
                if self._done.get(name) != version and now >= self._states[name]["next"] and not 0 <= now - int(version) / 1e9 < 2:
                    return self._start(name, script, version)

    def _start(self, name: str, script: Path, version: str) -> None:
        try:
            with self._log(name).open("wb") as log:
                proc = self._programs.start([script], script.parent, log, log, NOVUM_INSTALL=name)
        except OSError as e:
            return self._failed(name, version, str(e))
        self._now = {"name": name, "version": version, "proc": proc, "began": time.time()}
        self._pid.write_text(str(proc.pid))

    def _watch(self, now: dict[str, Any]) -> None:
        name, code, log = now["name"], now["proc"].poll(), self._log(now["name"])
        if code is None:
            if time.time() - now["began"] > SLOW and name in self._states:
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
        if name in self._states:
            self._problems.set(f"{name}/install", None)

    def _failed(self, name: str, version: str, why: str) -> None:
        s = self._states.get(name)
        if s and s["version"] == version:       # else it changed meanwhile, and runs again at once
            s["fails"] += 1
            s["next"] = time.time() + min(600, 5 * 2 ** s["fails"])     # the network may be away for a moment
            self._problems.set(f"{name}/install", why)

    def _left_over(self) -> bool:
        """If one still runs from before the core restarted. To end it could leave a package half installed."""
        try:
            return b"NOVUM_INSTALL=" in Path(f"/proc/{int(self._pid.read_text())}/environ").read_bytes()
        except (OSError, ValueError):
            return False

    def _log(self, name: str) -> Path:
        return self._run / f"{name.replace('/', '-')}.log"


def _version(script: Path) -> str:
    return str(script.stat().st_ctime_ns)
