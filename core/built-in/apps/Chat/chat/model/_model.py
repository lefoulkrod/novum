import json
import secrets
from pathlib import Path
from typing import Any

from chat.chats import Chats
from chat.files import read_json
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
    """What answers: a model of a provider, which is a model tool. Each chat has its own, in what Chats keeps about it. The last one that the user
    picked is in a file, as {"provider": "model-ollama", "model": "name"}. A new chat starts with that. The agent can change both, and they are
    read before each step."""

    def __init__(self, last: Path, chats: Chats, tools: Tools, programs: Programs, problems: Problems) -> None:
        """last is that file."""
        self._last, self._chats, self._tools, self._programs, self._problems = last, chats, tools, programs, problems
        self._limits: dict[tuple[str, str], int] = {}

    def providers(self) -> list[str]:
        """Every one there is."""
        return self._tools.names(TOOLS)

    def now(self, cid: str = "") -> tuple[str, str] | None:
        """The provider and the model that answer in a chat, or in a new one. None if none was picked yet."""
        return (_named(self._chats.about(self._chats.main(cid))) if cid else None) or _named(read_json(self._last))

    def keep(self, cid: str) -> None:
        """From now on this chat has a model of its own, so that it stays when another one is picked somewhere else."""
        main = self._chats.main(cid)
        if self._chats.exists(main) and not _named(self._chats.about(main)) and (now := self.now()):
            self._chats.note(main, provider=now[0], model=now[1])

    def pick(self, provider: str, model: str, cid: str = "") -> None:
        """For a chat, and for the new ones after it."""
        if cid:
            self._chats.note(self._chats.main(cid), provider=provider, model=model)
        self._last.write_text(json.dumps({"provider": provider, "model": model}) + "\n")

    def models(self, provider: str) -> dict[str, Any]:
        """The names of the models of a provider, or why it cannot say."""
        try:
            return {"models": self._run(self._tools.find(provider), "--list").split("\n"), "problem": None}
        except (NoAnswerError, RefusedError) as e:
            return {"models": [], "problem": str(e)}

    def limit(self, cid: str) -> int:
        """The most tokens that the model of a chat takes. 0 is not known."""
        now = self.now(cid)
        if now and not self._limits.get(now):
            try:
                self._limits[now] = int(json.loads(self._run(self._tools.find(now[0]), "--about", now[1])).get("limit") or 0)
            except (NoAnswerError, ValueError, AttributeError, TypeError, RefusedError):
                return 0
        return self._limits[now] if now else 0

    def ask(self, cid: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
        """The next message in a chat, and what that cost."""
        now = self.now(cid)
        if not now:
            raise NoAnswerError("There is no model yet. Pick one under the box you type in.")
        provider, model = now
        if provider not in self.providers():
            raise NoAnswerError(f"The program {provider} is not there any more. Pick another model under the box you type in.")
        given, program, built_in, key = json.dumps({"messages": messages, "tools": tools}), self._tools.find(provider), self._tools.built_in(provider), f"tools/{provider}"
        if program != built_in and built_in.exists():
            try:
                reply = self._reply(program, model, given)
                self._problems.set(key, None)
                return reply
            except NoAnswerError as e:      # with the built-in one, the agent can still work and repair its own
                self._problems.set(key, f"it did not work, so {built_in} was used. {e}")
                return self._reply(built_in, model, given)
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


def _named(value: dict[str, Any]) -> tuple[str, str] | None:
    provider, model = value.get("provider"), value.get("model")
    return (provider, model) if provider and model and isinstance(provider, str) and isinstance(model, str) else None
