import threading
import time
from collections.abc import Callable, Sequence
from typing import Any

from chat.chats import Chats, DamagedError
from chat.model import Model, NotConnectedError, ProviderError, TooLongError
from chat.plugins import Plugins
from chat.problems import Problems

from ._briefing import Briefing
from ._eyes import Eyes
from ._shell import Shell
from ._side import from_side, quote_note, side_note
from ._step import Step
from ._turn import Turn, stop_note

HOLD = 10           # seconds that somebody waits for news, before being told that there is none
PAUSE = 0.05        # seconds. What is written together is told together


def _cut_off(history: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The last message that is not a result, and its commands that have no result yet."""
    answered = 0
    while answered < len(history) and history[-1 - answered]["role"] == "tool":
        answered += 1
    last = history[-1 - answered] if answered < len(history) else {}
    return last, (last.get("tool_calls") or [])[answered:]


class Agent:
    def __init__(self, chats: Chats, model: Model, shell: Shell, eyes: Eyes, briefing: Briefing, plugins: Plugins,
                 problems: Problems, make_folders: Callable[[], None]) -> None:
        """make_folders() is called before each step, because the agent may have deleted some."""
        self._chats, self._model, self._shell, self._problems, self._make_folders = chats, model, shell, problems, make_folders
        self._step = Step(chats, model, shell, eyes, briefing, plugins, problems, self._notify)
        self._lock = threading.Lock()
        self._turns: dict[str, Turn] = {}        # chat id -> Turn, for chats that are working
        self._errors: dict[str, str] = {}       # chat id -> why it failed the last time. The first line is for the user, the rest is what exactly went wrong
        self._not_connected: set[str] = set()       # those of them where the user has to connect the provider

    def running(self, cid: str) -> bool:
        return cid in self._turns

    def behind(self, cid: str) -> list[int]:
        """The pids of its commands that run in the background. The agent goes on when one ends."""
        return self._shell.behind(cid)

    def since(self, cid: str) -> int | None:
        """When a chat began to work, in milliseconds. None if it does not."""
        turn = self._turns.get(cid)
        return turn.since if turn else None

    def news(self, cid: str, after: int) -> dict[str, Any]:
        """Waits until something is new in a chat that works, and gives what the model is writing. after is the mark that was given the last time."""
        if turn := self._turns.get(cid):
            turn.wait(after, HOLD)
            time.sleep(PAUSE)
        turn = self._turns.get(cid)
        return {"running": bool(turn), "mark": turn.mark if turn else 0, "draft": turn.draft() if turn else None}

    def error(self, cid: str) -> str | None:
        return self._errors.get(cid)

    def to_connect(self, cid: str) -> bool:
        """If it failed because the user has to connect the provider."""
        return cid in self._errors and cid in self._not_connected

    def say(self, cid: str, text: str, files: Sequence[str] = (), images: Sequence[str] = (), side: str | None = None,
            quoted: tuple[str, float | None, bool] | None = None) -> None:
        """A message from the user. files is what they sent with it, and images those pictures that the model is shown. With side, one of the side chats
        of this one, they tell this chat what came out of that. quoted has words of this chat that it is about, the time of a message near them, and if the
        agent said them."""
        more, notes = dict[str, Any](), list[str]()
        if side:
            more["from_side"], note = from_side(self._chats, cid, side, text)
            notes.append(note)
        if quoted:
            more["quote"] = {"words": quoted[0], "time": quoted[1]}
            notes.append(quote_note(self._chats, cid, *quoted))
        if files:
            more["files"] = [*files]
            notes.append("\n".join(["The user sent these files with the next message:" if text.strip() or images else "The user sent these files:", *files]))
        if images:
            more["images"] = [*images]
        if notes:
            more["notes"] = notes
        # One without words or pictures has nothing for the model but the notes
        self._start(cid, {"role": "user", "content": text, "for": "both" if text.strip() or images else "user", **more})

    def take_back(self, cid: str, time: float) -> None:
        """Remove what the user sent at that time, if the agent has not read it yet."""
        with self._lock:
            self._chats.take_back(cid, time)
            if (turn := self._turns.get(cid)) and not any(m["role"] == "user" for m in self._chats.waiting(cid)):
                turn.hurry = False

    def branch(self, source: str, cid: str, words: str = "", about: float | None = None) -> None:
        """Start a side chat that goes on from another chat, if there is none yet. words are what the user asks about, and about is the time of a message near them."""
        with self._lock:
            history = self._chats.read(source)
            if self._chats.read(cid) or not history:
                return
            self._chats.go_on(source, history, cid, words, about)
            for call in _cut_off(history)[1]:     # the other chat is in the middle of a step
                self._chats.append(cid, {"role": "tool", "for": "both", "tool_name": str(call.get("name") or "shell"), "tool_call_id": call.get("id"),
                                         "content": "[this command runs in the other chat, its result is not known here]"})
            self._chats.append(cid, {"role": "system", "content": side_note(self._chats, cid), "for": "model", "side": source})

    def again(self, cid: str) -> None:
        """Go on with a chat that failed, from where it was."""
        self._start(cid)

    def stop(self, cid: str) -> None:
        turn = self._turns.get(cid)
        if turn:
            turn.stop = True        # the shell sees it, and ends the command
        self._shell.stop(cid)

    def delete(self, cid: str) -> None:
        """Delete a chat and its side chats, also while they work."""
        with self._lock:
            for one in [cid, *self._chats.sides(cid)]:
                if turn := self._turns.pop(one, None):
                    with turn.writing:
                        turn.stop = turn.gone = True
                    turn.changed()
                if self._errors.pop(one, None):
                    self._problems.set("the last turn", None)
                self._problems.set(f"the length of chats/{one}", None)
                self._chats.delete(one)

    def resume(self) -> None:
        """Carry on with chats that a restart cut off. Commands are not run twice."""
        for cid in self._chats.ids():
            try:
                last, open_commands = _cut_off(self._chats.read(cid))
                waiting = self._chats.waiting(cid)
            except (DamagedError, OSError):
                continue        # it is left alone, and the agent is told
            for call in open_commands:
                self._chats.append(cid, {"role": "tool", "for": "both", "tool_name": str(call.get("name") or "shell"), "tool_call_id": call.get("id"),
                                         "content": "[this command was interrupted, its result is unknown]"})
            if last.get("tool_calls") or (last.get("role") in ("user", "system") and not last.get("stopped")) or waiting:
                self._start(cid)
        self._shell.report_lost(self._notify)

    def _notify(self, cid: str, text: str, ended: dict[str, Any], wake: bool) -> None:
        """Tell the agent that a command ended. With wake, it goes on, unless the user stopped the chat."""
        with self._lock:
            try:
                history = self._chats.read(cid)
            except DamagedError:
                return
            if not history:     # the chat was deleted
                return
            message = {"role": "system", "content": text, "for": "model", "ended": ended}
            if cid not in self._turns and (not wake or history[-1].get("stopped")):
                self._chats.append(cid, message)
                self._chats.append(cid, stop_note())
                return
        self._start(cid, message)

    def _start(self, cid: str, message: dict[str, Any] | None = None) -> None:
        with self._lock:
            self._errors.pop(cid, None)
            if message:
                self._chats.add_waiting(cid, message)
            if cid in self._turns:
                self._turns[cid].hurry |= message is not None and message["role"] == "user"
                return
            self._model.keep(cid)
            turn = self._turns[cid] = Turn()
        threading.Thread(target=self._run, args=(cid, turn), daemon=True).start()

    def _run(self, cid: str, turn: Turn) -> None:
        """Keep going until the model answers without using a tool."""
        try:
            for what in ("the last turn", f"the length of chats/{cid}"):
                self._problems.set(what, None)
            while True:
                with self._lock:
                    if turn.gone:
                        return
                    self._chats.take_waiting(cid)
                    turn.hurry = False
                    history = self._chats.read(cid)
                    unanswered = history and history[-1]["role"] != "assistant" and not history[-1].get("stopped")
                    if turn.stop or not unanswered:
                        if unanswered:      # mark the end, so a restart does not carry on with it
                            self._chats.append(cid, stop_note())
                        if not turn.stop:       # before it is done, so that a view that shows it can take this back
                            self._chats.note(cid, unseen=True)
                        del self._turns[cid]
                        turn.changed()
                        return
                self._make_folders()
                self._step.take(cid, turn)
        except Exception as e:
            if turn.gone:
                return
            known = isinstance(e, ProviderError | DamagedError)
            wrong = str(e) if known else f"Something went wrong in Chat itself.\n{type(e).__name__}: {e}"
            if isinstance(e, TooLongError):     # somebody else can repair that, because the agent of this chat cannot work
                self._problems.set(f"the length of chats/{cid}", f'its model does not take that much, so it stopped. To make room, change {self._chats.file(cid)}, which has one message in JSON on each line. Keep every line, but change "for" to "user" in the old ones. After those, add a line with a summary: {{"role": "system", "for": "both", "content": "..."}}. Then POST {{}} as JSON to /chats/{cid}/again of the API of Chat, and it goes on.')
            elif not isinstance(e, DamagedError):     # that is one already
                self._problems.set("the last turn", f"it stopped in the chat {cid}. {wrong}")
            with self._lock:
                self._errors[cid] = wrong
                (self._not_connected.add if isinstance(e, NotConnectedError) else self._not_connected.discard)(cid)
                self._turns.pop(cid, None)
            turn.changed()
