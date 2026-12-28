import os
import signal
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from novum.files import tail
from novum.problems import Problems
from novum.programs import Programs

from ._apps import App, Apps
from ._installs import Installs


class Runner:
    """Keeps the program called start of each app running. It gets the path of a socket in NOVUM_SOCKET, where it can answer the calls to its API, and
    the folder for what it saves in NOVUM_DATA."""

    def __init__(self, apps: Apps, installs: Installs, run: Path, programs: Programs, problems: Problems) -> None:
        """run is a folder for the sockets and for what the programs print."""
        self._apps, self._installs, self._run, self._programs, self._problems = apps, installs, run, programs, problems

    def socket(self, app: str) -> Path:
        return self._run / f"{app}.sock"

    def keep_running(self, also: Callable[[], None]) -> None:
        """Look after them for ever. also() is called every second."""
        self._kill_leftovers()
        running: dict[str, dict[str, Any]] = {}    # app -> {"proc", "version", "fails", "next"}
        while True:
            found = {a.name: a for a in self._apps.all().values() if (a.folder / "start").is_file()}
            for name in [n for n in running if n not in found]:
                self._end(running.pop(name))
                self._problems.set(f"apps/{name}/start", None)
            for name, app in found.items():
                try:
                    self._look_after(app, running.setdefault(name, {"proc": None, "version": None, "fails": 0, "next": 0}))
                except OSError as e:
                    self._problems.set(f"apps/{name}/start", str(e))
            also()
            time.sleep(1)

    def _kill_leftovers(self) -> None:
        """What still runs from before the core restarted."""
        for f in self._run.glob("*.pid"):
            try:
                if f"NOVUM_APP={f.stem}\0" in Path(f"/proc/{f.read_text()}/environ").read_text():
                    os.killpg(int(f.read_text()), signal.SIGKILL)
            except (OSError, ValueError):
                pass
            f.unlink()

    def _end(self, s: dict[str, Any]) -> None:
        if s["proc"]:
            self._programs.kill(s["proc"])
            s["proc"].wait()

    def _look_after(self, app: App, s: dict[str, Any]) -> None:
        name, script = app.name, app.folder / "start"
        key, log, now = f"apps/{name}/start", self._run / f"{name}.log", time.time()
        changed, installed = script.stat().st_ctime, self._installs.done(app)
        if installed is None:               # what it needs is being installed. One that runs already goes on until then
            return
        if (changed, installed) != s["version"]:        # new or changed
            if 0 <= now - changed < 2:      # it may still be being written
                return
            self._end(s)
            log.unlink(missing_ok=True)
            self._problems.set(key, None)
            s.update(proc=None, version=(changed, installed), fails=0, next=0)
        elif s["proc"]:
            code = s["proc"].poll()
            if code is None:
                if now - s["began"] > 60:   # it has settled
                    s["fails"] = 0
                    self._problems.set(key, None)
                return
            s["proc"] = None
            if code == 0:
                s["next"] = float("inf")
                self._problems.set(key, None)
            else:
                s["fails"] += 1
                s["next"] = now + min(60, 2 ** s["fails"])
                self._problems.set(key, f"ended {s['fails']} times, last with exit code {code}: {tail(log)}")
        if now >= s["next"]:
            s["next"] = now + 60            # if it cannot even be started, try again in a minute
            self.socket(name).unlink(missing_ok=True)
            app.data.mkdir(parents=True, exist_ok=True)
            with log.open("ab") as f:
                s["proc"] = self._programs.start([script], script.parent, f, f, NOVUM_APP=name, NOVUM_SOCKET=str(self.socket(name)), NOVUM_DATA=str(app.data))
            s["began"] = now
            (self._run / f"{name}.pid").write_text(str(s["proc"].pid))
