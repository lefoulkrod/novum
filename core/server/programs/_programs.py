import os
import pwd
import signal
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import IO


class Programs:
    """The programs that are the agent's. They run as its user, and not as root like the core."""

    def __init__(self, user: str, env: Mapping[str, str]) -> None:
        """env is the environment every program gets."""
        self._user = pwd.getpwnam(user)
        self._env = {**env, "HOME": self._user.pw_dir, "USER": user, "LOGNAME": user}

    def start(self, command: Sequence[str | Path], folder: Path, out: IO[bytes], err: IO[bytes], **env: str) -> subprocess.Popen[bytes]:
        """Start a program in a group of its own, so that kill also ends what it started."""
        for to in (out, err):       # else it could write there, but not open it by a name such as /dev/stderr
            os.fchown(to.fileno(), self._user.pw_uid, self._user.pw_gid)
        return self._start(command, folder, subprocess.DEVNULL, out, err, env)

    def ask(self, command: Sequence[str | Path], given: str, wait: float) -> tuple[int, str, str]:
        """Runs a program that is done soon. Gives its exit code, what it printed, and its errors. After wait seconds it is killed."""
        with self._start(command, Path(self._user.pw_dir), subprocess.PIPE, subprocess.PIPE, subprocess.PIPE, {}) as proc:
            try:
                out, err = proc.communicate(given.encode(), wait)
            except subprocess.TimeoutExpired:
                self.kill(proc)
                out, err = proc.communicate()
            return proc.returncode, out.decode(errors="replace"), err.decode(errors="replace")

    def _start(self, command: Sequence[str | Path], folder: Path, given: int, out: IO[bytes] | int, err: IO[bytes] | int, env: Mapping[str, str]) -> subprocess.Popen[bytes]:
        user = self._user
        return subprocess.Popen(command, cwd=folder, stdin=given, stdout=out, stderr=err, start_new_session=True,
                                user=user.pw_uid, group=user.pw_gid, extra_groups=os.getgrouplist(user.pw_name, user.pw_gid),
                                env={**self._env, **env})

    def note(self, proc: subprocess.Popen[bytes]) -> str:
        """What to write down to find it again after the core restarted: its pid and when it began, because another one can get the pid later."""
        return f"{proc.pid} {_began(proc.pid)}"

    def find(self, note: Path) -> int | None:
        """The pid in a file with such a note, if that program still runs."""
        try:
            pid, began = note.read_text().split()
            return int(pid) if _began(int(pid)) == began else None
        except (OSError, ValueError):
            return None

    def kill(self, proc: subprocess.Popen[bytes]) -> None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def _began(pid: int) -> str:
    """Anyone can read this of any program. Its environment only its own user can, and not even root in a container."""
    return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[19]
