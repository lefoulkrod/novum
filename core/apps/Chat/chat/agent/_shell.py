import json
import signal
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from chat.files import read_lines
from chat.programs import Programs

from ._turn import Turn

WAIT = 10           # seconds before a command is left running in the background, unless the agent picks another number
TRY = 30            # seconds that the shell gets for a command that does nothing

type Notify = Callable[[str, str, list[str]], None]        # is given the chat, a text and the pictures to show with it


class Shell:
    """The one tool the model has. It is a program that ships with novum, and it is always run by its full path."""

    def __init__(self, program: Path, recovery: Path, home: Path, output: Path, repairing: bool, programs: Programs) -> None:
        """home is where commands run. recovery is the program that starts recovery mode. repairing says that it is already on. output gets a note of what runs in the background."""
        self._program, self._recovery, self._home, self._output, self._repairing, self._programs = program, recovery, home, output, repairing, programs

    def definition(self) -> dict[str, Any]:
        return {"type": "function", "function": {
            "name": "shell",
            "description": f"Run a bash command as root. Each call is a new shell in {self._home}. If a command takes longer "
                           "than wait, it goes on in the background, and you get its pid and output file. You get a message when it "
                           "ends, even after you have answered the user, so do not keep checking on it. To see a picture, run `look FILE`.",
            "parameters": {"type": "object", "required": ["command"], "properties": {
                "command": {"type": "string"},
                "why": {"type": "string", "description": "What it is for, in a few words. The user reads this instead of the command, "
                                                         "for example: Check the free disk space"},
                "wait": {"type": "number", "description": f"Seconds to wait for it. {WAIT} if left out. Use 0 for something that "
                                                          f"keeps running, and more when you can do nothing until it is done."}}},
        }}

    def run(self, cid: str, turn: Turn, command: str, wait: Any, notify: Notify) -> tuple[dict[str, Any], bool]:
        """Run a command. Gives what the model is told, and whether it went to the background without the model asking.
        notify is called when a command in the background ends."""
        try:
            wait = WAIT if wait is None else float(wait)
        except (TypeError, ValueError):
            wait = WAIT
        proc = self._start(command, wait)
        began, first = time.monotonic(), _Line(proc)
        hurried = False
        while not first.ready(0.02):
            if turn.stop:
                proc.send_signal(signal.SIGTERM)
            elif turn.hurry and not hurried and time.monotonic() - began > 1:       # the user sent a message. Let quick commands finish
                hurried = True
                proc.send_signal(signal.SIGUSR1)
        said = first.value
        if not said or said["status"] != "exit code 0" and not turn.stop:       # find out if it is the command or the shell that does not work
            self._check(said)
        if not said:
            return {"role": "tool", "tool_name": "shell", "content": f"[the shell stopped with exit code {proc.wait()}, the result is not known]"}, False
        status = said["status"]
        if said["running"]:
            why = "It is in the background because the user sent a message. Answer that now, before anything else. " if turn.hurry and wait > 0 else ""
            status += f". {why}You get a message when it ends, so do not wait for it or check on it."
            job = self._output / f"{Path(said['output']).stem}.job"
            job.parent.mkdir(parents=True, exist_ok=True)
            job.write_text(json.dumps({"chat": cid, "pid": said["pid"], "command": command, "output": said["output"]}))
            threading.Thread(target=_report, args=(cid, proc, said, job, command, notify), daemon=True).start()
        else:
            proc.wait()
        result: dict[str, Any] = {"role": "tool", "tool_name": "shell", "content": f"{said['content']}\n[{status}]".strip()}
        if said["images"]:
            result["images"] = said["images"]
        return result, said["running"] and wait > 0

    def _start(self, command: str, wait: float) -> subprocess.Popen[bytes]:
        return self._programs.start([self._program, "--json", "--wait", str(wait)], self._program.parent, subprocess.PIPE, given=command)

    def _check(self, said: dict[str, Any] | None) -> None:
        """Without a shell the agent can repair nothing. If it does not even run echo, novum starts again in recovery mode."""
        if self._repairing or (said and said["running"] and said["content"].strip()):
            return
        proc = self._start("echo ok", TRY)
        line = _Line(proc)
        line.ready(TRY + 10)
        if not line.value or line.value["content"].strip() != "ok":
            self._programs.kill(proc)
            why = f"The shell does not work any more. It could not run `echo ok`: {json.dumps(line.value)[:500]}"
            self._programs.run([self._recovery, "on", why], "")
            time.sleep(TRY)     # novum ends this program now. Until then, no more steps without a shell

    def report_lost(self, notify: Notify) -> None:
        """Tell the agent about commands in the background that nobody waits for since a restart. They still run if only the agent restarted."""
        for file in self._output.glob("*.job"):
            for job in read_lines(file, "chat"):
                notify(str(job["chat"]), f"The command with pid {job.get('pid')} was interrupted. It may still be running. It was: {str(job.get('command'))[:200]}\n"
                                         f"Its output is in {job.get('output')}.", [])
            file.unlink()


class _Line:
    """The next line of JSON that a program prints, read without holding anything up."""

    def __init__(self, proc: subprocess.Popen[bytes]) -> None:
        self.value: dict[str, Any] | None = None        # None if it printed none
        self._thread = threading.Thread(target=self._read, args=(proc,), daemon=True)
        self._thread.start()

    def _read(self, proc: subprocess.Popen[bytes]) -> None:
        try:
            self.value = json.loads(proc.stdout.readline() if proc.stdout else b"")
        except ValueError:
            pass

    def ready(self, wait: float) -> bool:
        self._thread.join(wait)
        return not self._thread.is_alive()


def _report(cid: str, proc: subprocess.Popen[bytes], said: dict[str, Any], job: Path, command: str, notify: Notify) -> None:
    last = _Line(proc)
    while not last.ready(60):
        pass
    proc.wait()
    end = last.value or {"status": "nobody knows how", "end": "", "images": []}
    job.unlink(missing_ok=True)
    notify(cid, f"The command with pid {said['pid']} ended: {end['status']}. It was: {command[:200]}\n"
                f"Its output is in {said['output']}. The end of it:\n{end['end']}", end["images"])
