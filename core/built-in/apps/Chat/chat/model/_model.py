import json
import secrets
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from chat.chats import Chats
from chat.files import read_json
from chat.plugins import Tools
from chat.problems import Problems
from chat.programs import Programs

REFUSED, NOT_CONNECTED, TEMPORARY, TOO_LONG = 3, 4, 5, 6     # exit codes of a provider. /core/help/providers.md says what it does
PAUSES = (5, 10, 20)        # seconds before it is asked again, when what went wrong is only temporary


class ProviderError(Exception):
    """There is no answer. The first line says why to the user, and the rest is what the service said."""


class NoAnswerError(ProviderError):
    pass


class RefusedError(ProviderError):
    """The model will not take these messages."""


class TooLongError(RefusedError):
    """They are more than the model takes."""


class NotConnectedError(ProviderError):
    """The user has to connect the provider first, or again."""


class TemporaryError(ProviderError):
    """It can work when it is asked again."""


class StoppedError(Exception):
    """The user did not want the rest of the answer."""


class Model:
    """What answers: a model of a provider, which is a program. Each chat has its own, in what Chats keeps about it. The last one that the user
    picked is in a file, as {"provider": "ollama", "model": "name"}, with an "effort" if it must not think as much as it does by itself. A new chat starts with that. The agent can change both, and they are
    read before each step."""

    def __init__(self, last: Path, chats: Chats, providers: Tools, programs: Programs, problems: Problems) -> None:
        """last is that file."""
        self._last, self._chats, self._providers, self._programs, self._problems = last, chats, providers, programs, problems
        self._known: dict[tuple[str, str], dict[str, Any]] = {}        # what providers said about their models

    def providers(self) -> list[str]:
        """Every one there is."""
        return self._providers.names()

    def ready(self) -> list[dict[str, Any]]:
        """What the user calls each, and if it can be asked now, such as when it has its key. It says so itself. One that does not is taken as ready."""
        def about(name: str) -> dict[str, Any]:
            try:
                said = json.loads(self._run(self._providers.find(name), "--setup"))
                return {"id": name, "name": str(said["name"]), "ready": bool(said["ready"])}
            except (ProviderError, ValueError, LookupError, TypeError):
                return {"id": name, "name": name.capitalize(), "ready": True}

        with ThreadPoolExecutor(16) as pool:
            return sorted(pool.map(about, self.providers()), key=lambda p: p["name"].lower())

    def now(self, cid: str = "") -> tuple[str, str] | None:
        """The provider and the model that answer in a chat, or in a new one. None if none was picked yet."""
        return _named(self._picked(cid))

    def effort(self, cid: str = "") -> str:
        """How much it thinks, as its provider calls that. Empty is as much as it does by itself."""
        return str(self._picked(cid).get("effort") or "")

    def _picked(self, cid: str) -> dict[str, Any]:
        own = self._chats.about(self._chats.main(cid)) if cid else {}
        return own if _named(own) else read_json(self._last)

    def keep(self, cid: str) -> None:
        """From now on this chat has a model of its own, so that it stays when another one is picked somewhere else."""
        main = self._chats.main(cid)
        if self._chats.exists(main) and not _named(self._chats.about(main)) and (now := self.now()):
            self._chats.note(main, provider=now[0], model=now[1], effort=self.effort())

    def pick(self, provider: str, model: str, cid: str = "", effort: str = "") -> None:
        """For a chat, and for the new ones after it."""
        if cid:
            self._chats.note(self._chats.main(cid), provider=provider, model=model, effort=effort)
        self._last.write_text(json.dumps({"provider": provider, "model": model, **({"effort": effort} if effort else {})}) + "\n")

    def models(self, provider: str) -> dict[str, Any]:
        """The names of the models of a provider, or why it cannot say."""
        try:
            return {"models": self._run(self._providers.find(provider), "--list").split("\n"), "problem": None}
        except ProviderError as e:
            return {"models": [], "problem": str(e)}

    def about(self, provider: str, model: str) -> dict[str, Any]:
        """What a model can do: {"limit", "sees", "efforts"}. The efforts are how much it can be asked to think, in any order. What is not known is 0, None or empty."""
        said = self._about(provider, model)
        efforts = said.get("efforts")
        return {"limit": _limit(said), "sees": _sees(said), "efforts": [str(e) for e in efforts] if isinstance(efforts, list) else []}

    def _about(self, provider: str, model: str) -> dict[str, Any]:
        """What a provider says about a model. Nothing if it cannot."""
        try:
            said = json.loads(self._run(self._providers.find(provider), "--about", model))
        except (ProviderError, ValueError):
            return {}
        return said if isinstance(said, dict) else {}

    def limit(self, cid: str) -> int:
        """The most tokens that the model of a chat takes. 0 is not known, such as before Ollama loads it, and then it is asked again the next time."""
        if (now := self.now(cid)) and not self._known.get(now, {}).get("limit"):
            self._known.pop(now, None)
        return _limit(self._facts(cid))

    def sees(self, cid: str) -> bool | None:
        """If the model of a chat can see pictures. None is not known."""
        return _sees(self._facts(cid))

    def _facts(self, cid: str) -> dict[str, Any]:
        """What the provider says about the model of a chat. It is asked only until it says something."""
        now = self.now(cid)
        if now and not self._known.get(now):
            self._known[now] = self._about(*now)
        return self._known[now] if now else {}

    def ask(self, cid: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], again: Callable[[str], None],
            piece: Callable[[str, str], None], stopped: Callable[[], bool]) -> tuple[dict[str, Any], dict[str, Any]]:
        """The next message in a chat, and what that cost. piece(kind, text) is called with each piece of it as it comes, where kind is thinking, text,
        calling, which is the name of a tool, or arguments, for the tool that was named last. again(why) is called when all pieces are void: with what
        went wrong while it waits, and with nothing when it asks again. When stopped() is true, it ends with a StoppedError."""
        def reply(program: Path) -> tuple[dict[str, Any], dict[str, Any]]:
            for pause in PAUSES:
                try:
                    return self._reply(program, model, given, piece, stopped)
                except TemporaryError as e:
                    again(str(e))
                end = time.monotonic() + pause
                while time.monotonic() < end and not stopped():
                    time.sleep(0.05)
                again("")
            return self._reply(program, model, given, piece, stopped)

        now = self.now(cid)
        if not now:
            raise NoAnswerError("There is no model yet. Pick one.")
        provider, model = now
        if provider not in self.providers():
            raise NoAnswerError(f"The program {provider} is not there any more. Pick another model.")
        effort = self.effort(cid)
        given = json.dumps({"messages": messages, "tools": tools, **({"effort": effort} if effort else {})})
        program, built_in, key = self._providers.find(provider), self._providers.built_in(provider), f"providers/{provider}"
        if program != built_in and built_in.exists():
            try:
                answer = reply(program)
                self._problems.set(key, None)
                return answer
            except NoAnswerError as e:      # with the built-in one, the agent can still work and repair its own
                self._problems.set(key, f"it did not work, so {built_in} was used. {e}")
                again("")
                return reply(built_in)
        self._problems.set(key, None)       # its own was deleted
        return reply(program)

    def _reply(self, program: Path, model: str, given: str, piece: Callable[[str, str], None],
               stopped: Callable[[], bool]) -> tuple[dict[str, Any], dict[str, Any]]:
        reply: dict[str, Any] = {}
        known: set[str] = set()

        def read(line: str) -> None:
            try:
                said = json.loads(line)
            except ValueError:
                return
            if not isinstance(said, dict):
                return
            if isinstance(said.get("message"), dict):       # the whole answer, at the end. It counts, and not the pieces
                reply.update(said)
            for kind in ("thinking", "text", "calling", "arguments"):
                if isinstance(said.get(kind), str):
                    piece(kind, said[kind])

        start = time.time()
        try:
            code, wrong = self._programs.follow([program, model], given, read, stopped)
        except OSError as e:
            raise NoAnswerError(f"The program {program.name} does not start.\n{e}") from e
        if not stopped():
            _check(program, code, wrong)
        elif not reply:
            raise StoppedError
        if not reply:
            raise NoAnswerError(f"The program {program.name} gave an answer that cannot be read.\nIts last line must be an object with a message.")
        message = {**reply["message"], "role": "assistant"}
        if cut := reply.get("cut"):     # the last command may be half of one
            message.pop("tool_calls", None)
            message["content"] = f"{message.get('content') or ''}\n\n[cut off here: {cut}]".strip()
        for call in message.get("tool_calls") or []:        # not every service names its calls, and a result says which one it is of
            if not call.get("id") or call["id"] in known:
                call["id"] = f"call_{secrets.token_hex(8)}"
            known.add(call["id"])
        said = reply.get("usage")
        usage: dict[str, Any] = said if isinstance(said, dict) else {}
        if usage.get("out") == 0 and not message.get("content") and not message.get("tool_calls"):      # or the chat would end without a word
            raise NoAnswerError(f"{model} gave no answer. Try again, or pick another model.")
        tokens = {f"tokens_{k}": usage[k] if isinstance(usage.get(k), int) else 0 for k in ("in", "cached", "out")}
        return message, {"model": model, "time": start, "seconds": round(time.time() - start, 1), **tokens, **({"service": usage["service"]} if usage.get("service") else {})}

    def _run(self, program: Path, *args: str) -> str:
        """What it prints."""
        try:
            proc = self._programs.run([program, *args], "")
        except OSError as e:
            raise NoAnswerError(f"The program {program.name} does not start.\n{e}") from e
        _check(program, proc.returncode, proc.stderr.decode(errors="replace"))
        return proc.stdout.decode(errors="replace").strip()


def _named(value: dict[str, Any]) -> tuple[str, str] | None:
    provider, model = value.get("provider"), value.get("model")
    return (provider, model) if provider and model and isinstance(provider, str) and isinstance(model, str) else None


def _limit(said: dict[str, Any]) -> int:
    """The most tokens that a model takes, of what its provider said about it. 0 is not known."""
    try:
        return int(said.get("limit") or 0)
    except (ValueError, TypeError):
        return 0


def _sees(said: dict[str, Any]) -> bool | None:
    found = said.get("sees")
    return found if isinstance(found, bool) else None


def _check(program: Path, code: int, wrong: str) -> None:
    """Raise what a program says is wrong."""
    if not code:
        return
    why, _, rest = wrong.strip().partition("\n")
    if not why or why.startswith("Traceback"):      # it did not say it, because it has a mistake itself
        why, rest = f"The program {program.name} does not work.", f"{why}\n{rest}\nIt ended with exit code {code}."
    said = f"{why}\n{rest.strip()[-1000:]}".strip()
    raise {REFUSED: RefusedError, NOT_CONNECTED: NotConnectedError, TEMPORARY: TemporaryError, TOO_LONG: TooLongError}.get(code, NoAnswerError)(said)
