import filecmp
import json
import os
import secrets
from pathlib import Path
from typing import Any

from chat.programs import Programs, program_of

TOOLS = "model-*"   # what a model tool is called. /core/help/models.md says what it does
REFUSED = 3         # the exit code that says that the model will not take these messages


class RefusedError(Exception):
    """The model will not take these messages."""


class Model:
    """What answers in every chat: one model of one model tool. A file says which, as {"tool": "model-ollama", "model": "name"}. The picker
    writes it, and the agent can too. It is read before each step."""

    def __init__(self, setting: Path, first: tuple[str, str], tools: Path, originals: Path, programs: Programs) -> None:
        """first is the tool and the model when there is no setting. tools is the folder with the tools. originals has those that novum came with,
        for when the agent breaks one."""
        self._setting, self._first, self._tools, self._originals, self._programs = setting, first, tools, originals, programs
        self._limits: dict[tuple[str, str], int] = {}
        self.problems: dict[str, str] = {}      # what is wrong with the setting, or with a tool that the agent made or changed

    def tools(self) -> list[str]:
        """Every model tool there is."""
        return sorted(f.name for f in self._tools.glob(TOOLS) if _runs(program_of(f)))

    def now(self) -> tuple[str, str]:
        """The tool and the model in use."""
        key = str(self._setting)
        try:
            value = json.loads(self._setting.read_text())
            tool, model = value["tool"], value["model"]
            if tool not in self.tools() or not isinstance(model, str) or not model:
                raise ValueError(f"there is no model {model!r} of a tool {tool!r}. The tools are {', '.join(self.tools())}")
        except FileNotFoundError:
            tool, model = self._first
        except (OSError, ValueError, LookupError, TypeError) as e:
            self.problems[key] = f"it cannot be used, so {' '.join(self._first)} answers. {type(e).__name__}: {e}"
            return self._first
        self.problems.pop(key, None)
        return tool, model

    def pick(self, tool: str, model: str) -> None:
        self._setting.write_text(json.dumps({"tool": tool, "model": model}) + "\n")

    def models(self, tool: str) -> dict[str, Any]:
        """The names of the models of a tool, or why it cannot say."""
        try:
            return {"models": self._run(self._find(tool), "--list").split("\n"), "problem": None}
        except (OSError, RefusedError) as e:
            return {"models": [], "problem": str(e)}

    def limit(self) -> int:
        """The most tokens the model in use takes. 0 is not known."""
        tool, model = now = self.now()
        if not self._limits.get(now):
            try:
                self._limits[now] = int(json.loads(self._run(self._find(tool), "--about", model)).get("limit") or 0)
            except (OSError, ValueError, AttributeError, TypeError, RefusedError):
                return 0
        return self._limits[now]

    def ask(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
        """Its next message, and what that cost."""
        tool, model = self.now()
        given, program, key = json.dumps({"messages": messages, "tools": tools}), self._find(tool), f"tools/{tool}"
        if not self._is_original(tool, program):
            try:
                reply = self._reply(program, model, given)
                self.problems.pop(key, None)
                return reply
            except (OSError, ValueError, LookupError, TypeError, AttributeError) as e:      # with an original, the agent can still work and repair its own
                tool, model = (tool, model) if (self._originals / tool).exists() else self._first
                program = program_of(self._originals / tool)
                self.problems[key] = f"it did not work, so {program} {model} was used. {e}"
        return self._reply(program, model, given)

    def _find(self, tool: str) -> Path:
        own = program_of(self._tools / tool)
        return own if _runs(own) else program_of(self._originals / tool)

    def _is_original(self, tool: str, program: Path) -> bool:
        original = program_of(self._originals / tool)
        return original.is_file() and filecmp.cmp(program, original, shallow=False)

    def _reply(self, program: Path, model: str, given: str) -> tuple[dict[str, Any], dict[str, Any]]:
        reply = json.loads(self._run(program, model, given=given))
        message, known = {**reply["message"], "role": "assistant"}, set()
        for call in message.get("tool_calls") or []:        # not every service names its calls, and a result says which one it is of
            if not call.get("id") or call["id"] in known:
                call["id"] = f"call_{secrets.token_hex(8)}"
            known.add(call["id"])
        return message, {"model": model, "time": reply.get("time", 0), "seconds": reply.get("seconds", 0),
                         "tokens_in": reply.get("tokens_in", 0), "tokens_out": reply.get("tokens_out", 0)}

    def _run(self, program: Path, *args: str, given: str = "") -> str:
        """What it prints."""
        proc = self._programs.run([program, *args], given)
        said = proc.stderr.decode(errors="replace").strip()[-1000:]
        if proc.returncode == REFUSED:
            raise RefusedError(said)
        if proc.returncode:
            raise OSError(said or f"{program} ended with exit code {proc.returncode}")
        return proc.stdout.decode(errors="replace").strip()


def _runs(program: Path) -> bool:
    return program.is_file() and os.access(program, os.X_OK)
