import subprocess
from collections.abc import Mapping
from pathlib import Path

from chat.files import tail
from chat.problems import Problems
from chat.programs import Programs

WAIT = 10           # seconds a script may take
SHOW = 20_000       # characters of what it prints that the model sees


class Plugins:
    """Folders with scripts that run around each step, and text for the model. Those of the agent are in the folder plugins in the data of this app, and those
    that come with it in the folder plugins next to its code. One of the agent is used in place of one with the same name that comes with the app, and if it
    is empty, that one is off. A plugin has any of these files:

    - prompt.md: added to the instructions, in every chat.
    - before: runs before each step. What it prints is shown to the model for that step. It may edit the chat file.
    - after: runs after each step.

    The scripts are executable, in any language, run in their own folder, and have 10 seconds. They get CHAT_ID, CHAT_FILE, TOKENS_USED and
    TOKENS_LIMIT. The last two are the size of the last step and the most the model can take. A step is one answer of the model, with the commands
    that it runs. A name that starts with a dot is off."""

    def __init__(self, folders: list[Path], output: Path, programs: Programs, own: Mapping[str, str], problems: Problems) -> None:
        """The first of the folders that has a plugin with a name counts. own is the environment that says which app they are of."""
        self._folders, self._output, self._programs, self._own, self._problems = folders, output, programs, own, problems

    def _having(self, name: str) -> list[Path]:
        found = {p.name: p for folder in reversed(self._folders) for p in folder.glob("[!.]*")}
        return [found[n] / name for n in sorted(found) if (found[n] / name).is_file()]

    def prompts(self) -> list[str]:
        return [p.read_text(errors="replace").strip() for p in self._having("prompt.md")]

    def run(self, name: str, cid: str, **env: str) -> list[str]:
        """Run a script in every plugin that has it. Returns what they printed."""
        said = []
        for script in self._having(name):
            key, out, err = f"plugins/{script.parent.name}/{name}", self._output / f"{cid}.out", self._output / f"{cid}.err"
            try:
                with out.open("wb") as o, err.open("wb") as e:
                    proc = self._programs.start([script], script.parent, o, e, CHAT_ID=cid, **self._own, **env)
                code = proc.wait(WAIT)
                wrong = f"exit code {code}: {tail(err)}" if code else None
            except subprocess.TimeoutExpired:
                self._programs.kill(proc)
                wrong = f"stopped, it took more than {WAIT} seconds"
            except OSError as e:
                wrong = str(e)
            self._problems.set(key, wrong)
            if not wrong:
                said.append(out.read_text(errors="replace")[:SHOW].strip())
        return [s for s in said if s]
