from concurrent.futures import ThreadPoolExecutor
from typing import Any

from chat.chats import Chats
from chat.model import Model, RefusedError, StoppedError
from chat.plugins import Plugins
from chat.problems import Problems

from ._briefing import Briefing
from ._eyes import Eyes
from ._shell import Notify, Shell
from ._turn import STOPPED, Turn


class Step:
    """Asks the model for its next message, and does what it says."""

    def __init__(self, chats: Chats, model: Model, shell: Shell, eyes: Eyes, briefing: Briefing, plugins: Plugins,
                 problems: Problems, notify: Notify) -> None:
        self._chats, self._model, self._shell, self._eyes, self._briefing, self._plugins = chats, model, shell, eyes, briefing, plugins
        self._problems, self._notify = problems, notify

    def take(self, cid: str, turn: Turn) -> None:
        try:
            message = self._ask(cid, turn)
        except StoppedError:        # what it wrote until then stays
            draft = turn.draft() or {"thinking": "", "text": ""}
            self._keep(cid, turn, {"role": "assistant", "content": f"{draft['text']}\n\n{STOPPED}".strip(),
                                   **({"thinking": draft["thinking"]} if draft["thinking"] else {})})
            return
        self._keep(cid, turn, message)
        if calls := message.get("tool_calls") or []:
            with ThreadPoolExecutor(len(calls)) as pool:        # side by side. The results are kept in the order of the calls, because not every model names them
                for call, result in zip(calls, pool.map(lambda c: self._do(cid, turn, c), calls), strict=True):
                    self._keep(cid, turn, {**result, "tool_call_id": call.get("id")})
        if not turn.gone:
            self._run_plugins("after", cid)

    def _do(self, cid: str, turn: Turn, call: dict[str, Any]) -> dict[str, Any]:
        """Run one call. Gives what the model is told."""
        name, args = call.get("name"), call.get("arguments")
        given = args if isinstance(args, dict) else {}
        if turn.stop:
            text = "[the user pressed stop, this was not run]"
        elif name == "shell" and isinstance(given.get("command"), str):
            return self._shell.run(cid, turn, given["command"], given.get("wait"), self._notify)
        elif name == "look" and isinstance(given.get("path"), str):
            return self._eyes.run(given["path"])
        else:
            text = "[not run: there is only shell, with a command, and look, with a path]"
        return {"role": "tool", "tool_name": str(name or "shell"), "content": text}

    def _keep(self, cid: str, turn: Turn, message: dict[str, Any]) -> None:
        with turn.writing:
            if not turn.gone:
                images = self._chats.keep_pictures(cid, message.get("images") or [])
                shows = self._chats.keep_shown(cid, str(message.get("content") or "")) if message["role"] == "assistant" else {}
                self._chats.append(cid, {**message, **({"images": images} if images else {}), **({"shows": shows} if shows else {})})
        turn.begin(None)

    def _run_plugins(self, name: str, cid: str) -> list[str]:
        return self._plugins.run(name, cid, CHAT_FILE=str(self._chats.file(cid)), TOKENS_USED=str(self._chats.used(cid)),
                                 TOKENS_LIMIT=str(self._model.limit(cid)))

    def _ask(self, cid: str, turn: Turn) -> dict[str, Any]:
        said = self._run_plugins("before", cid)     # first, because it may edit the chat
        chat, briefing = self._chats.file(self._chats.origin(cid)), self._briefing      # a side chat begins just like the other one, so that the model does not have to read all of that again
        core, full = briefing.core(chat), briefing.full(chat)
        said += briefing.now()
        history = [_for_model(m) for m in self._chats.read(cid)]
        # What plugins say goes last, so that the model's cache of everything above it still works.
        extra = [{"role": "system", "content": "\n\n".join(said)}] if said else []
        try:
            message = self._send(cid, turn, len(history), [{"role": "system", "content": full}, *history, *extra])
            self._problems.set("the last step", None)
            return message
        except RefusedError as e:
            if full == core and not extra:
                raise
            # Something the agent made may be the cause. Without it, the agent can still work and repair it.
            self._problems.set("the last step", f"it only worked without your plugins and tool list. With them: {e}")
            note = f"Your plugins and tool list were left out of this step. With them, the model refused: {e}\nFind what is wrong and repair it."
            try:
                return self._send(cid, turn, len(history), [{"role": "system", "content": core}, *history, {"role": "system", "content": note}])
            except RefusedError:
                self._problems.set("the last step", None)     # they were not the cause
                raise

    def _send(self, cid: str, turn: Turn, at: int, messages: list[dict[str, Any]]) -> dict[str, Any]:
        """at is which message of the chat the answer will be."""
        turn.begin(at)
        tools = [self._shell.definition(), *([] if self._model.sees(cid) is False else [self._eyes.definition()])]
        message, cost = self._model.ask(cid, messages, tools, lambda why: turn.begin(at, why), turn.add, lambda: turn.stop)
        self._chats.log_step(cid, cost)
        return message


def _for_model(message: dict[str, Any]) -> dict[str, Any]:
    """With what the user sent besides the text: what came out of a side chat, what they quote, and where the files are."""
    files, parts = message.get("files"), [str(message.get("content") or "")]
    if files and isinstance(files, list):
        parts.append(f"<system-message>\nThe user sent these files with this message:\n{chr(10).join(map(str, files))}\n</system-message>")
    for more in (message.get("quote"), message.get("from_side")):
        if isinstance(more, dict) and more.get("note"):
            parts.insert(0, f"<system-message>\n{more['note']}\n</system-message>")
    return {**{k: v for k, v in message.items() if k not in ("time", "from_side", "quote", "shows")}, "content": "\n\n".join(p for p in parts if p)}
