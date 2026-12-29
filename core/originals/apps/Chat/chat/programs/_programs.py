import contextlib
import os
import signal
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import IO


class Programs:
    def __init__(self, env: Mapping[str, str]) -> None:
        """env is the environment every program gets."""
        self._env = env

    def start(self, command: Sequence[str | Path], folder: Path, out: IO[bytes] | int, err: IO[bytes] | int | None = None,
              given: str | None = None, **env: str) -> subprocess.Popen[bytes]:
        """Start a program in a group of its own, so that kill also ends what it started. given is its input."""
        proc = subprocess.Popen(command, cwd=folder, stdin=subprocess.DEVNULL if given is None else subprocess.PIPE, stdout=out, stderr=err,
                                start_new_session=True, env={**self._env, **env})
        if proc.stdin and given is not None:
            try:
                with proc.stdin:
                    proc.stdin.write(given.encode(errors="replace"))
            except BrokenPipeError:     # it ended without reading it
                pass
        return proc

    def run(self, command: Sequence[str | Path], given: str, **env: str) -> subprocess.CompletedProcess[bytes]:
        """Run a program to its end, and keep what it prints. given is its input."""
        return subprocess.run(command, input=given.encode(errors="replace"), capture_output=True, env={**self._env, **env}, check=False)

    def kill(self, proc: subprocess.Popen[bytes]) -> None:
        """The second time as root, for what it started with sudo."""
        with contextlib.suppress(OSError):
            os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(OSError):
            self.run(["sudo", "-n", "kill", "-KILL", "--", f"-{proc.pid}"], "")
