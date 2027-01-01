import contextlib
import json
import os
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

type Notify = Callable[[str, str, dict[str, Any], bool], None]        # is given the chat, a text, which command ended as {"command", "status"}, and if the agent goes on with it


class _Running:
    """The shell that runs a command. It answers in a file and not to this program, so that the answer is there after a restart too: a line of JSON when the
    command ends or goes to the background, and another one when it ends there."""

    def __init__(self, file: Path, proc: subprocess.Popen[bytes] | None, shell: int, began: str) -> None:
        """proc is None if it is from before a restart. shell is its pid, and began tells it from another program that got that pid later."""
        self._file, self._proc, self._shell, self._began = file.open("rb"), proc, shell, began
        self._lines, self._rest = list[bytes](), b""
        self.stopped = False        # the user pressed stop
        self.pid = 0                # what the agent knows the command by, once it is in the background

    def runs(self) -> bool:
        return self._proc.poll() is None if self._proc else bool(self._began) and began(self._shell) == self._began

    def answer(self, number: int, **parts: type) -> dict[str, Any] | None:
        """Line 0 or 1, or None if there is none yet. Empty if it does not have these parts."""
        over = not self.runs()      # first, because it can answer and end meanwhile
        *lines, self._rest = (self._rest + self._file.read()).split(b"\n")
        self._lines += lines
        if over and self._rest:     # it left the last line open
            self._lines, self._rest = [*self._lines, self._rest], b""
        if number >= len(self._lines):
            return {} if over else None
        try:
            value = json.loads(self._lines[number].decode(errors="replace"))
        except ValueError:
            return {}
        return value if isinstance(value, dict) and all(isinstance(value.get(k), kind) for k, kind in parts.items()) else {}

    def signal(self, what: int) -> None:
        if self.runs():
            with contextlib.suppress(OSError):
                os.kill(self._shell, what)

    def stop(self) -> None:
        self.stopped = True
        self.signal(signal.SIGTERM)


class Shell:
    """The tool with which the model does all it does. It is a program like its other tools, so the agent can change it. When its own does not work, the built-in one runs until it changes."""

    def __init__(self, tools: Tools, home: Path, background: Path, programs: Programs, problems: Problems) -> None:
        """home is where commands run. background is a folder for what the shell answers, and a note of each command that runs there."""
        self._tools, self._home, self._background, self._programs, self._problems = tools, home, background, programs, problems
        self._behind: dict[str, list[_Running]] = {}        # by chat
        self._left = {file.with_suffix(".said"): job for file in background.glob("*.job") for job in read_lines(file)[0][:1]
                      if job.keys() >= {"chat", "pid", "command", "output", "shell", "began"}}      # what ran in the background before a restart
        for file in [*background.glob("*.said"), *background.glob("*.job")]:
            if file.with_suffix(".said") not in self._left:     # nobody waits for these
                file.unlink()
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
                           "step.",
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
        self._background.mkdir(parents=True, exist_ok=True)
        file = self._background / f"{time.time_ns()}.said"
        try:
            with file.open("xb") as out:
                proc = self._programs.start([tool, "--wait", str(wait)], tool.parent, out, given=command)
        except OSError as e:        # such as when its first line names a program that is not there
            file.unlink(missing_ok=True)
            if self._gave_up(tool, str(e)):
                return self.run(cid, turn, command, wait, notify)
            return {"role": "tool", "tool_name": "shell", "content": f"[the shell did not start, so this was not run. {e}]"}
        shell, start = _Running(file, proc, proc.pid, began(proc.pid)), time.monotonic()
        hurried = False
        while (said := shell.answer(0, running=bool, pid=int, output=str, content=str, status=str)) is None:
            if time.monotonic() - start > wait + TRY:       # it hangs
                break
            if turn.stop:
                shell.signal(signal.SIGTERM)
            elif turn.hurry and not hurried and time.monotonic() - start > 1 and _listens(proc):       # the user sent a message. Let quick commands finish
                hurried = True
                shell.signal(signal.SIGUSR1)
            time.sleep(0.02)
        if not said:
            file.unlink(missing_ok=True)
            self._programs.kill(proc)
            why = f"the shell stopped with exit code {proc.wait()}"
            note = f". This was your own, {tool}. The built-in one runs until you change it" if self._gave_up(tool, why) else ""
            return {"role": "tool", "tool_name": "shell", "content": f"[{why}, the result is not known{note}]"}
        self._problems.set("shell", self._wrong if self._broken else None)
        status = said["status"]
        if said["running"]:
            why = "It is in the background because the user sent a message. Answer that now, before anything else. " if turn.hurry and wait > 0 else ""
            status += f". {why}You get a message when it ends, so do not wait for it or check on it."
            job = {"chat": cid, "pid": said["pid"], "command": command, "output": said["output"], "shell": proc.pid, "began": began(proc.pid)}
            file.with_suffix(".job").write_text(json.dumps(job))
            self._wait_for(shell, file, job, notify)
            if turn.stop:       # the user pressed it just before this was in the list
                shell.stop()
        else:
            file.unlink(missing_ok=True)
            proc.wait()
        return {"role": "tool", "tool_name": "shell", "content": f"{said['content']}\n[{status}]".strip()}

    def behind(self, cid: str) -> list[int]:
        """The pids of the commands of a chat that run in the background."""
        return [b.pid for b in self._behind.get(cid, [])]

    def stop(self, cid: str) -> None:
        """End what a chat runs in the background."""
        for behind in [*self._behind.get(cid, [])]:
            behind.stop()

    def pick_up(self, notify: Notify) -> None:
        """Wait again for the commands that ran in the background before a restart. They go on if only this program restarted."""
        for file, job in self._left.items():
            file.touch()        # the agent may have deleted it
            self._wait_for(_Running(file, None, job["shell"], job["began"]), file, job, notify)

    def _wait_for(self, shell: _Running, file: Path, job: dict[str, Any], notify: Notify) -> None:
        """Tell the agent when a command in the background ends."""
        cid, shell.pid = job["chat"], job["pid"]
        self._behind.setdefault(cid, []).append(shell)

        def wait() -> None:
            while (last := shell.answer(1, status=str, end=str)) is None or shell.runs():
                time.sleep(0.2)
            for suffix in (".job", ".said"):
                file.with_suffix(suffix).unlink(missing_ok=True)
            status = "the user stopped it" if shell.stopped else last.get("status", "interrupted")
            how = f"ended: {status}" if last or shell.stopped else "was interrupted. It may still be running"
            try:
                notify(cid, f"The command with pid {shell.pid} {how}. It was: {str(job['command'])[:200]}\n"
                            f"Its output is in {job['output']}.{' The end of it:' if last else ''}\n{last.get('end', '')}".strip(), {"command": shell.pid, "status": status}, not shell.stopped)
            finally:
                self._behind[cid].remove(shell)     # after that, so that the chat works all the time until the agent goes on

        threading.Thread(target=wait, daemon=True).start()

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


def _listens(proc: subprocess.Popen[bytes]) -> bool:
    """If it has said what to do on USR1. Until then, and that can take a while on a busy computer, the signal would end it."""
    try:
        caught = re.search(r"SigCgt:\s*(\w+)", Path(f"/proc/{proc.pid}/status").read_text())
    except OSError:     # it has just ended
        return False
    return bool(caught and int(caught[1], 16) >> (signal.SIGUSR1 - 1) & 1)


def began(pid: int) -> str:
    """When a program began. Empty if it does not run."""
    try:
        state, *more = Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()
    except OSError:
        return ""
    return "" if state == "Z" else more[18]
