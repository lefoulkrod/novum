import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from server.files import write_json
from server.programs import Programs

LAST = "other"      # the provider for all the rest comes last. The others are in the order of their names
QUICK, LONG = 40, 180       # seconds for a provider to say something about itself, and for a model to answer. One on a slow computer has to be loaded first
# It has a tool, because a model that can use none is of no use to an agent
TEST = """{"messages": [{"role": "user", "content": "This is a test. Say hello in one word."}],
  "tools": [{"type": "function", "function": {"name": "shell", "description": "Runs a command", "parameters": {
    "type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}}]}"""


class Providers:
    """Novum comes with some, and one of the agent's with the same name runs instead. Each is a program that says itself how the user connects it, so the
    core knows no service and no key."""

    def __init__(self, built_in: Path, own: Path, picked: tuple[Path, ...], programs: Programs) -> None:
        """own are those of the agent. picked are the files that get the model that the user picks here, as {"provider", "model"}. Whatever runs an agent
        can start with that. The first one has to be there."""
        self._built_in, self._own, self._picked, self._programs = built_in, own, picked, programs

    def missing(self) -> bool:
        """If there is no model to start with, so that the user has to pick one."""
        try:
            value = json.loads(self._picked[0].read_text())
            return not (value["model"] and self._find(value["provider"]))
        except (OSError, ValueError, LookupError, TypeError):
            return True

    def all(self) -> list[dict[str, Any]]:
        """What each says about its setup, with its "id". One that says nothing works too, but the user cannot connect it."""
        names = {f.name for folder in (self._built_in, self._own) for f in folder.glob("[!.]*")}
        with ThreadPoolExecutor(16) as pool:
            found = [p for p in pool.map(self.one, names) if p]
        return sorted(found, key=lambda p: (p["id"] == LAST, str(p["name"]).lower()))

    def one(self, name: str, address: str = "") -> dict[str, Any] | None:
        """The same for one. With an address, what it needs for that one."""
        done, said = self._run(name, "--setup", *([address] if address else []))
        try:
            value = json.loads(said) if done else {}
            return {**value, "id": name} if value["name"] else None
        except (ValueError, LookupError, TypeError):
            return None

    def models(self, name: str) -> dict[str, Any]:
        """The names of its models, or why it cannot say."""
        done, said = self._run(name, "--list")
        return {"models": said.split("\n") if done and said else [], "problem": None if done else said}

    def connect(self, name: str, address: str) -> str | None:
        """Gives a provider its address. Says what is wrong, if anything is."""
        done, said = self._run(name, "--connect", address)
        return None if done else said

    def test(self, name: str, model: str) -> str | None:
        """Sends a message to a model, and picks it if there is an answer. Says what is wrong, if anything is."""
        done, said = self._run(name, model, given=TEST, wait=LONG)
        if done:
            for file in self._picked:
                write_json(file, {"provider": name, "model": model})
        return None if done else said

    def _find(self, name: str) -> Path | None:
        if "/" in name or name.startswith("."):
            return None
        return next((f for folder in (self._own, self._built_in) if (f := folder / name).is_file() and os.access(f, os.X_OK)), None)

    def _run(self, name: str, *args: str, given: str = "", wait: float = QUICK) -> tuple[bool, str]:
        """If it worked, and what it printed. If not, why, in words for the user first."""
        program = self._find(name)
        if not program or (args[0][:1] == "-" and args[0] not in ("--setup", "--list", "--connect")):
            return False, f"There is no {name}."
        began = time.monotonic()
        try:
            code, out, err = self._programs.ask([program, *args], given, wait)
        except (OSError, ValueError) as e:
            return False, f"The program {name} does not start.\n{e}"
        if code == 0:
            return True, out.strip()
        if time.monotonic() - began >= wait:
            return False, f"There was no answer in {wait / 60:.0f} minutes. Try again, or pick another model."
        return False, f"The program {name} does not work.\n{err.strip()[-1000:]}" if not err.strip() or err.startswith("Traceback") else err.strip()[:1000]
