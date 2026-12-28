import json
from pathlib import Path
from typing import Any

from chat.programs import Programs

REFUSED = 3         # the exit code that says that the model will not take these messages


class RefusedError(Exception):
    """The model will not take these messages."""


class Model:
    """A program that takes a conversation and gives the next message. The agent can have its own, by the same name in its tools."""

    def __init__(self, name: str, shipped: Path, programs: Programs) -> None:
        self._name, self._shipped, self._programs = name, shipped, programs
        self._known: dict[str, Any] = {}
        self.problem: str | None = None     # what is wrong with the agent's own one

    def limit(self) -> int:
        """The most tokens it takes. 0 is not known."""
        if not self._known:
            try:
                self._known = self._run(self._shipped, "--about")
            except (OSError, ValueError):
                return 0
        return int(self._known.get("limit") or 0)

    def ask(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
        """Its next message, and what that cost. A picture in a message is a path."""
        given, own = json.dumps({"messages": messages, "tools": tools}), self._programs.find(self._name)
        if own and Path(own) != self._shipped:
            try:
                reply = self._reply(Path(own), given)
                self.problem = None
                return reply
            except (OSError, ValueError, LookupError, TypeError) as e:       # the agent can still work with the shipped one, and repair its own
                self.problem = f"it did not work, so {self._shipped} was used. {e}"
        return self._reply(self._shipped, given)

    def _reply(self, program: Path, given: str) -> tuple[dict[str, Any], dict[str, Any]]:
        reply = self._run(program, given=given)
        message = {**reply["message"], "role": "assistant"}
        return message, {"time": reply.get("time", 0), "seconds": reply.get("seconds", 0),
                         "tokens_in": reply.get("tokens_in", 0), "tokens_out": reply.get("tokens_out", 0)}

    def _run(self, program: Path, *args: str, given: str = "") -> dict[str, Any]:
        proc = self._programs.run([program, *args], given)
        said = proc.stderr.decode(errors="replace").strip()[-1000:]
        if proc.returncode == REFUSED:
            raise RefusedError(said)
        if proc.returncode:
            raise OSError(said or f"{program} ended with exit code {proc.returncode}")
        value = json.loads(proc.stdout)
        if not isinstance(value, dict):
            raise ValueError(f"{program} did not print a JSON object")
        return value
