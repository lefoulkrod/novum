import json
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from novum.files import read_lines, tail
from novum.programs import Programs

from ._turn import Turn

WAIT = 10           # seconds before a command is left running in the background, unless the agent picks another number
SHOW = 20_000       # characters of output the model sees

type Notify = Callable[[str, str, list[str]], None]        # is given the chat, a text and the pictures to show with it


class Shell:
    """The one tool the model has."""

    def __init__(self, home: Path, output: Path, tools: Sequence[Path], programs: Programs) -> None:
        """Commands run in home, and can use the programs in the folders in tools by name. output gets what they print."""
        self._home, self._output, self._tools, self._programs = home, output, tools, programs

    def definition(self) -> dict[str, Any]:
        return {"type": "function", "function": {
            "name": "shell",
            "description": f"Run a bash command as root. Each call is a new shell in {self._home}. If a command takes longer "
                           f"than wait, it goes on in the background, and you get its pid and output file. You get a message when it "
                           f"ends, even after you have answered the user, so do not keep checking on it. To see a picture, run `look FILE`.",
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
        job = self._output / str(time.time_ns())
        script, out, codes = (job.with_suffix(s) for s in (".sh", ".txt", ".codes"))
        # The command goes in a file, so that `pkill -f` and `pgrep -f` do not match the shell that runs them.
        script.write_text(f"PATH={':'.join(map(str, self._tools))}:$PATH\ntrap 'echo \"${{PIPESTATUS[*]}}\" > {codes}' EXIT\n{command}\n")
        with out.open("wb") as f:
            proc = self._programs.start(["/bin/bash", "-l", script], self._home, f, NOVUM_JOB=str(job))
        turn.proc, began = proc, time.monotonic()
        # When the user sends a message, stop waiting, but let quick commands finish.
        while proc.poll() is None and (past := time.monotonic() - began) < wait and not (turn.hurry and past > 1):
            time.sleep(0.02)
        turn.proc = None
        background = proc.returncode is None
        if background:
            why = "It is in the background because the user sent a message. Answer that now, before anything else. " if turn.hurry and wait > 0 else ""
            status = f"still running, pid {proc.pid}, output in {out}. {why}You get a message when it ends, so do not wait for it or check on it."
            job.with_suffix(".job").write_text(json.dumps({"chat": cid, "pid": proc.pid, "command": command}))
            threading.Thread(target=_report, args=(cid, proc, job, command, notify), daemon=True).start()
        else:
            status = _ended(proc, job)
        text = out.read_text(errors="replace")
        if len(text) > SHOW:
            text = f"{text[:SHOW // 2]}\n[... middle cut, full output in {out} ...]\n{text[-SHOW // 2:]}"
        result: dict[str, Any] = {"role": "tool", "tool_name": "shell", "content": f"{text}\n[{status}]".strip()}
        if not background and (pictures := _pictures(job)):
            result["images"] = pictures
        return result, background and wait > 0

    def report_lost(self, notify: Notify) -> None:
        """Tell the agent about commands in the background that nobody waits for since a restart. They still run if only the core restarted."""
        for file in self._output.glob("*.job"):
            for job in read_lines(file, "chat"):
                notify(job["chat"], f"The command with pid {job['pid']} was interrupted. It may still be running. It was: {job['command'][:200]}\n"
                                    f"Its output is in {file.with_suffix('.txt')}.", _pictures(file))
            file.unlink()


def _ended(proc: subprocess.Popen[bytes], job: Path) -> str:
    codes, status = job.with_suffix(".codes"), f"exit code {proc.returncode}"
    parts = tail(codes).split()     # a failure earlier in a pipe is easy to miss
    if parts and parts[-1] == str(proc.returncode) and any(p not in ("0", "141") for p in parts[:-1]):
        status += f", but parts of the pipe ended with {' | '.join(parts)}"
    for suffix in (".codes", ".sh", ".job"):
        job.with_suffix(suffix).unlink(missing_ok=True)
    return status


def _pictures(job: Path) -> list[str]:
    """The pictures the command wants the model to see. The program look writes them down."""
    file = job.with_suffix(".look")
    paths = file.read_text(errors="replace").splitlines() if file.exists() else []
    file.unlink(missing_ok=True)
    return paths


def _report(cid: str, proc: subprocess.Popen[bytes], job: Path, command: str, notify: Notify) -> None:
    proc.wait()
    out = job.with_suffix(".txt")
    notify(cid, f"The command with pid {proc.pid} ended: {_ended(proc, job)}. It was: {command[:200]}\n"
                f"Its output is in {out}. The end of it:\n{tail(out, 2000)}", _pictures(job))
