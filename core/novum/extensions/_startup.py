import os
import signal
import time
from pathlib import Path
from typing import Any

from novum.files import tail
from novum.programs import Programs


class Startup:
    """Programs in a folder that are kept running."""

    def __init__(self, folder: Path, home: Path, pids: Path, programs: Programs) -> None:
        self._folder, self._home, self._pids, self._programs = folder, home, pids, programs
        self.problems: dict[str, str] = {}      # "startup/<name>" -> what went wrong

    def run(self) -> None:
        """Look after them for ever."""
        self._kill_leftovers()
        running: dict[str, dict[str, Any]] = {}    # name -> {"proc", "version", "fails", "next"}
        while True:
            found = {f.name: f for f in self._folder.glob("[!.]*") if f.is_file() and f.suffix != ".log"}
            for name in [n for n in running if n not in found]:
                self._end(running.pop(name))
                self.problems.pop(f"startup/{name}", None)
            for name, script in found.items():
                try:
                    self._look_after(name, script, running.setdefault(name, {"proc": None, "version": 0, "fails": 0, "next": 0}))
                except OSError as e:
                    self.problems[f"startup/{name}"] = str(e)
            time.sleep(1)

    def _kill_leftovers(self) -> None:
        """What still runs from before the core restarted."""
        for f in self._pids.glob("*.pid"):
            try:
                if f"NOVUM_STARTUP={f.stem}\0" in Path(f"/proc/{f.read_text()}/environ").read_text():
                    os.killpg(int(f.read_text()), signal.SIGKILL)
            except (OSError, ValueError):
                pass
            f.unlink()

    def _end(self, s: dict[str, Any]) -> None:
        if s["proc"]:
            self._programs.kill(s["proc"])
            s["proc"].wait()

    def _look_after(self, name: str, script: Path, s: dict[str, Any]) -> None:
        key, log, version, now = f"startup/{name}", self._folder / f"{name}.log", script.stat().st_ctime, time.time()
        if version != s["version"]:         # new or changed
            if 0 <= now - version < 2:         # it may still be being written
                return
            self._end(s)
            log.unlink(missing_ok=True)
            self.problems.pop(key, None)
            s.update(proc=None, version=version, fails=0, next=0)
        elif s["proc"]:
            code = s["proc"].poll()
            if code is None:
                if now - s["began"] > 60:   # it has settled
                    s["fails"] = 0
                    self.problems.pop(key, None)
                return
            s["proc"] = None
            if code == 0:
                s["next"] = float("inf")
                self.problems.pop(key, None)
            else:
                s["fails"] += 1
                s["next"] = now + min(60, 2 ** s["fails"])
                self.problems[key] = f"ended {s['fails']} times, last with exit code {code}: {tail(log)}"
        if now >= s["next"]:
            s["next"] = now + 60            # if it cannot even be started, try again in a minute
            with log.open("ab") as f:
                s["proc"] = self._programs.start([script], self._home, f, f, NOVUM_STARTUP=name)
            s["began"] = now
            (self._pids / f"{name}.pid").write_text(str(s["proc"].pid))
