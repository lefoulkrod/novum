import json
import re
import signal
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from chat.files import read_lines
from chat.plugins import Tools
from chat.problems import Problems
from chat.programs import Programs

from ._turn import Turn

WAIT = 10           # seconds before a command is left running in the background, unless the agent picks another number
TRY = 30            # seconds that the shell gets to answer, besides wait

type Notify = Callable[[str, str, list[str], bool], None]        # is given the chat, a text, the pictures to show with it, and if the agent goes on with it


class _Behind:
    """A command that runs in the background."""

    def __init__(self, proc: subprocess.Popen[bytes], pid: int) -> None:
        """proc is the shell that waits for it, and pid is what the agent knows it by."""
        self.proc, self.pid = proc, pid
        self.stopped = False        # the user pressed stop

    def stop(self) -> None:
        self.stopped = True
        self.proc.send_signal(signal.SIGTERM)


class Shell:
    """The one tool the model has. It is a tool like the others, so the agent can change it. When its own does not work, the built-in one runs until it changes."""

    def __init__(self, tools: Tools, home: Path, background: Path, programs: Programs, problems: Problems) -> None:
        """home is where commands run. background is a folder for a note of each command that runs there."""
        self._tools, self._home, self._background, self._programs, self._problems = tools, home, background, programs, problems
        self._behind: dict[str, list[_Behind]] = {}        # by chat
        self._wrong = ""
        self._broken = 0        # when its own was last changed, if that one does not work

    def definition(self) -> dict[str, Any]:
        return {
            "name": "shell",
            "description": f"Run a bash command. You are an ordinary user, and can use sudo. Each call is a new shell in {self._home}. If a command takes longer "
                           "than wait, it goes on in the background, and you get its pid and output file. You get a message when it "
                           "ends, even after you have answered the user, so do not keep checking on it. Until then the user sees that you "
                           "are still working, so end one that you do not need any more. Several calls in one step run side by side, "
                           "at the same time. When one needs another to be done first, put both in one command, or make the second call in your next "
                           "step. To see a picture, run `look FILE`.",
            "parameters": {"type": "object", "required": ["command"], "properties": {
                "command": {"type": "string"},
                "why": {"type": "string", "description": "What it is for, in a few words. The user reads this instead of the command, "
                                                         "for example: Check the free disk space"},
                "wait": {"type": "number", "description": f"Seconds to wait for it. {WAIT} if left out. Use 0 for something that "
                                                          f"keeps running, and more when you can do nothing until it is done."}}},
        }

    def run(self, cid: str, turn: Turn, command: str, wait: Any, notify: Notify) -> dict[str, Any]:
        """Run a command. Gives what the model is told. It can run several at the same time.
        notify is called when a command in the background ends."""
        try:
            wait = WAIT if wait is None else float(wait)
        except (TypeError, ValueError):
            wait = WAIT
        tool = self._pick()
        try:
            proc = self._programs.start([tool, "--wait", str(wait)], tool.parent, subprocess.PIPE, given=command)
        except OSError as e:        # such as when its first line names a program that is not there
            if self._gave_up(tool, str(e)):
                return self.run(cid, turn, command, wait, notify)
            return {"role": "tool", "tool_name": "shell", "content": f"[the shell did not start, so this was not run. {e}]"}
        began, first = time.monotonic(), _first(proc)
        hurried = False
        while not first.ready(0.02):
            if time.monotonic() - began > wait + TRY:       # it hangs
                break
            if turn.stop:
                proc.send_signal(signal.SIGTERM)
            elif turn.hurry and not hurried and time.monotonic() - began > 1 and _listens(proc):       # the user sent a message. Let quick commands finish
                hurried = True
                proc.send_signal(signal.SIGUSR1)
        said = first.value
        if not said:
            self._programs.kill(proc)
            why = f"the shell stopped with exit code {proc.wait()}"
            note = f". This was your own, {tool}. The built-in one runs until you change it" if self._gave_up(tool, why) else ""
            return {"role": "tool", "tool_name": "shell", "content": f"[{why}, the result is not known{note}]"}
        self._problems.set("shell", self._wrong if self._broken else None)
        status = said["status"]
        if said["running"]:
            why = "It is in the background because the user sent a message. Answer that now, before anything else. " if turn.hurry and wait > 0 else ""
            status += f". {why}You get a message when it ends, so do not wait for it or check on it."
            job = self._background / f"{Path(said['output']).stem}.job"
            job.parent.mkdir(parents=True, exist_ok=True)
            job.write_text(json.dumps({"chat": cid, "pid": said["pid"], "command": command, "output": said["output"]}))
            behind = _Behind(proc, said["pid"])
            self._behind.setdefault(cid, []).append(behind)
            threading.Thread(target=self._report, args=(cid, behind, said, job, command, notify), daemon=True).start()
            if turn.stop:       # the user pressed it just before this was in the list
                behind.stop()
        else:
            proc.wait()
        result: dict[str, Any] = {"role": "tool", "tool_name": "shell", "content": f"{said['content']}\n[{status}]".strip()}
        if said["images"]:
            result["images"] = said["images"]
        return result

    def behind(self, cid: str) -> list[int]:
        """The pids of the commands of a chat that run in the background."""
        return [b.pid for b in self._behind.get(cid, [])]

    def stop(self, cid: str) -> None:
        """End what a chat runs in the background."""
        for behind in [*self._behind.get(cid, [])]:
            behind.stop()

    def _report(self, cid: str, behind: _Behind, said: dict[str, Any], job: Path, command: str, notify: Notify) -> None:
        last = _Line(behind.proc, status=str, end=str, images=list)
        while not last.ready(60):
            pass
        behind.proc.wait()
        end = last.value or {"status": "nobody knows how", "end": "", "images": []}
        job.unlink(missing_ok=True)
        status = "the user stopped it" if behind.stopped else end["status"]
        try:
            notify(cid, f"The command with pid {said['pid']} ended: {status}. It was: {command[:200]}\n"
                        f"Its output is in {said['output']}. The end of it:\n{end['end']}", end["images"], not behind.stopped)
        finally:
            self._behind[cid].remove(behind)        # after that, so that the chat works all the time until the agent goes on

    def _pick(self) -> Path:
        tool = self._tools.find("shell")
        if tool == self._tools.built_in("shell") or tool.stat().st_ctime_ns != self._broken:
            self._broken = 0
            return tool
        return self._tools.built_in("shell")

    def _gave_up(self, tool: Path, why: str) -> bool:
        """If it was its own that did not work, so that the built-in one runs from now on."""
        if tool == self._tools.built_in("shell"):
            return False
        self._broken, self._wrong = tool.stat().st_ctime_ns, f"{tool} does not work, so the built-in one runs until it changes. {why}"
        self._problems.set("shell", self._wrong)
        return True

    def report_lost(self, notify: Notify) -> None:
        """Tell the agent about commands in the background that nobody waits for since a restart. They still run if only the agent restarted."""
        for file in self._background.glob("*.job"):
            for job in read_lines(file):
                notify(str(job.get("chat")), f"The command with pid {job.get('pid')} was interrupted. It may still be running. It was: {str(job.get('command'))[:200]}\n"
                                         f"Its output is in {job.get('output')}.", [], True)
            file.unlink()


class _Line:
    """The next line of JSON that a program prints, read without holding anything up."""

    def __init__(self, proc: subprocess.Popen[bytes], **parts: type) -> None:
        """parts are what must be in it."""
        self.value: dict[str, Any] | None = None        # None if it printed none, or one without those parts
        self._parts = parts
        self._thread = threading.Thread(target=self._read, args=(proc,), daemon=True)
        self._thread.start()

    def _read(self, proc: subprocess.Popen[bytes]) -> None:
        try:
            value = json.loads(proc.stdout.readline().decode(errors="replace") if proc.stdout else "")
        except ValueError:
            return
        if isinstance(value, dict) and all(isinstance(value.get(k), kind) for k, kind in self._parts.items()):
            self.value = value

    def ready(self, wait: float) -> bool:
        self._thread.join(wait)
        return not self._thread.is_alive()


def _listens(proc: subprocess.Popen[bytes]) -> bool:
    """If it has said what to do on USR1. Until then, and that can take a while on a busy computer, the signal would end it."""
    try:
        caught = re.search(r"SigCgt:\s*(\w+)", Path(f"/proc/{proc.pid}/status").read_text())
    except OSError:     # it has just ended
        return False
    return bool(caught and int(caught[1], 16) >> (signal.SIGUSR1 - 1) & 1)


def _first(proc: subprocess.Popen[bytes]) -> _Line:
    return _Line(proc, running=bool, pid=int, output=str, content=str, status=str, images=list)
