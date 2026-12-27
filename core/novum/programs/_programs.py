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

    def start(self, command: Sequence[str | Path], folder: Path, out: IO[bytes] | int, err: IO[bytes] | int = subprocess.STDOUT,
              **env: str) -> subprocess.Popen[bytes]:
        """Start a program in a group of its own, so that kill also ends what it started."""
        return subprocess.Popen(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                start_new_session=True, env={**self._env, **env})

    def kill(self, proc: subprocess.Popen[bytes]) -> None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
