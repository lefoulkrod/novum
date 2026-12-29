import contextlib
import hashlib
import os
import signal
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from server.files import make_folder
from server.logs import Logs
from server.problems import Problems
from server.programs import Programs

from ._apps import App, Apps
from ._installs import Installs

TRIES = 3           # how often one that fails is started, before it has to change
SETTLED = 60        # seconds after which one that runs has not failed


class Runner:
    """Keeps the program called start of each app running. It gets the path of a socket in NOVUM_SOCKET, where it can answer the calls to its API, and
    the folder for what it saves in NOVUM_DATA."""

    def __init__(self, apps: Apps, installs: Installs, run: Path, sockets: Path, programs: Programs, problems: Problems, logs: Logs) -> None:
        """run is a folder for a note of what runs. sockets is one that the apps can write in."""
        self._apps, self._installs, self._run, self._sockets = apps, installs, run, sockets
        self._programs, self._problems, self._logs = programs, problems, logs

    def socket(self, app: str) -> Path:
        """The path of a socket has at most 107 bytes, and the name of an app can be longer."""
        return self._sockets / f"{hashlib.sha256(os.fsencode(app)).hexdigest()[:16]}.sock"

    def keep_running(self, also: Callable[[], None]) -> None:
        """Look after them for ever. also() is called every second."""
        self._kill_leftovers()
        running: dict[str, dict[str, Any]] = {}    # app -> {"proc", "version", "fails", "done"}
        while True:
            found = {a.name: a for a in self._apps.all().values() if (a.folder / "start").is_file()}
            for name in [n for n in running if n not in found]:
                self._end(running.pop(name))
                self._problems.set(f"apps/{name}/start", None)
                self._problems.forget(name)
            for name, app in found.items():
                try:
                    self._look_after(app, running.setdefault(name, {"proc": None, "version": None, "fails": 0, "done": False}))
                except OSError as e:
                    self._problems.set(f"apps/{name}/start", str(e))
            also()
            time.sleep(1)

    def _kill_leftovers(self) -> None:
        """What still runs from before the core restarted."""
        for f in self._run.glob("*.pid"):
            if pid := self._programs.find(f):
                with contextlib.suppress(OSError):
                    os.killpg(pid, signal.SIGKILL)
            f.unlink()

    def _end(self, s: dict[str, Any]) -> None:
        if s["proc"]:
            self._programs.kill(s["proc"])
            s["proc"].wait()

    def _look_after(self, app: App, s: dict[str, Any]) -> None:
        name, script = app.name, app.folder / "start"
        key, log, now = f"apps/{name}/start", self._logs.of_app(name), time.time()
        changed, installed = script.stat().st_ctime, self._installs.done(app)
        version = (script, changed, installed)      # the agent can make a version of its own of a built-in app, or delete it
        if installed is None:               # what it needs is being installed. One that runs already goes on until then
            return
        if version != s["version"]:         # new or changed
            if 0 <= now - changed < 2:      # it may still be being written
                return
            self._end(s)
            self._problems.set(key, None)
            s.update(proc=None, version=version, fails=0, done=False)
        elif s["proc"]:
            code = s["proc"].poll()
            if code is None:
                if now - s["began"] > SETTLED:
                    s["fails"] = 0
                    self._problems.set(key, None)
                return
            if code:                        # what it started can still run, and be in the way of the next try
                self._programs.kill(s["proc"])
            s["proc"] = None
            s["fails"] += code != 0
            s["done"] = code == 0 or s["fails"] == TRIES
            stopped = ", so it is not started again until it changes, or after `touch`" if s["done"] else ""
            self._problems.set(key, f"failed {s['fails']} times{stopped}. The last exit code is {code}: {s['printed'].end()}" if code else None)
        if not s["done"]:
            s["done"] = True                # if it cannot even be started, trying again does not help
            self.socket(name).unlink(missing_ok=True)
            make_folder(app.data)
            self._problems.forget(name)
            to, s["printed"] = self._logs.begin(log)
            with to:
                s["proc"] = self._programs.start([script], script.parent, to, to, NOVUM_APP=name, NOVUM_SOCKET=str(self.socket(name)), NOVUM_DATA=str(app.data))
            s.update(began=now, done=False)
            (self._run / f"{name}.pid").write_text(self._programs.note(s["proc"]))
