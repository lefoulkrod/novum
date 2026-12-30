import json
import secrets
from pathlib import Path
from typing import Any

from chat.plugins import Tools
from chat.problems import Problems
from chat.programs import Programs

TOOLS = "model-"    # how the name of a model tool starts. /core/help/models.md says what it does
REFUSED = 3         # the exit code that says that the model will not take these messages


class RefusedError(Exception):
    """The model will not take these messages. The first line says why to the user, and the rest is what the service said."""


class NoAnswerError(Exception):
    """There is no answer, for another reason. The lines are the same."""


class Model:
    """What answers in every chat: one model of one model tool. A file says which, as {"tool": "model-ollama", "model": "name"}. The picker
    writes it, and the agent can too. It is read before each step."""

    def __init__(self, setting: Path, first: tuple[str, str], tools: Tools, programs: Programs, problems: Problems) -> None:
        """first is the tool and the model when there is no setting."""
        self._setting, self._first, self._tools, self._programs, self._problems = setting, first, tools, programs, problems
        self._limits: dict[tuple[str, str], int] = {}

    def tools(self) -> list[str]:
        """Every model tool there is."""
        return self._tools.names(TOOLS)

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
            self._problems.set(key, f"it cannot be used, so {' '.join(self._first)} answers. {type(e).__name__}: {e}")
            return self._first
        self._problems.set(key, None)
        return tool, model

    def pick(self, tool: str, model: str) -> None:
        self._setting.write_text(json.dumps({"tool": tool, "model": model}) + "\n")

    def models(self, tool: str) -> dict[str, Any]:
        """The names of the models of a tool, or why it cannot say."""
        try:
            return {"models": self._run(self._tools.find(tool), "--list").split("\n"), "problem": None}
        except (NoAnswerError, RefusedError) as e:
            return {"models": [], "problem": str(e)}

    def limit(self) -> int:
        """The most tokens the model in use takes. 0 is not known."""
        tool, model = now = self.now()
        if not self._limits.get(now):
            try:
                self._limits[now] = int(json.loads(self._run(self._tools.find(tool), "--about", model)).get("limit") or 0)
            except (NoAnswerError, ValueError, AttributeError, TypeError, RefusedError):
                return 0
        return self._limits[now]

    def ask(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
        """Its next message, and what that cost."""
        tool, model = self.now()
        given, program, key = json.dumps({"messages": messages, "tools": tools}), self._tools.find(tool), f"tools/{tool}"
        if program != self._tools.built_in(tool):
            try:
                reply = self._reply(program, model, given)
                self._problems.set(key, None)
                return reply
            except NoAnswerError as e:      # with a built-in one, the agent can still work and repair its own
                tool, model = (tool, model) if self._tools.built_in(tool).exists() else self._first
                program = self._tools.built_in(tool)
                self._problems.set(key, f"it did not work, so {program} {model} was used. {e}")
        else:
            self._problems.set(key, None)       # its own was deleted
        return self._reply(program, model, given)

    def _reply(self, program: Path, model: str, given: str) -> tuple[dict[str, Any], dict[str, Any]]:
        said, known = self._run(program, model, given=given), set()
        try:
            reply = json.loads(said.split("\n")[-1])       # the lines before it are pieces of the answer, as they came
            message = {**reply["message"], "role": "assistant"}
        except (ValueError, LookupError, TypeError) as e:
            raise NoAnswerError(f"The program {program.name} gave an answer that cannot be read.\n{type(e).__name__}: {e}\n{said[-500:]}") from e
        for call in message.get("tool_calls") or []:        # not every service names its calls, and a result says which one it is of
            if not call.get("id") or call["id"] in known:
                call["id"] = f"call_{secrets.token_hex(8)}"
            known.add(call["id"])
        return message, {"model": model, "time": reply.get("time", 0), "seconds": reply.get("seconds", 0),
                         "tokens_in": reply.get("tokens_in", 0), "tokens_out": reply.get("tokens_out", 0)}

    def _run(self, program: Path, *args: str, given: str = "") -> str:
        """What it prints."""
        try:
            proc = self._programs.run([program, *args], given)
        except OSError as e:
            raise NoAnswerError(f"The program {program.name} does not start.\n{e}") from e
        why, _, rest = proc.stderr.decode(errors="replace").strip().partition("\n")
        if not why or why.startswith("Traceback"):      # it did not say it, because it has a mistake itself
            why, rest = f"The program {program.name} does not work.", f"{why}\n{rest}\nIt ended with exit code {proc.returncode}."
        said = f"{why}\n{rest.strip()[-1000:]}".strip()
        if proc.returncode == REFUSED:
            raise RefusedError(said)
        if proc.returncode:
            raise NoAnswerError(said)
        return proc.stdout.decode(errors="replace").strip()
