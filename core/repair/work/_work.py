import json
import threading
import time
import traceback
from collections.abc import Callable
from pathlib import Path

from chat.agent import Agent
from chat.chats import Chats, DamagedError
from chat.model import Model

from repair.broken import CHAT, Broken, Look

from ._before import Before
from ._one import AGAIN, HEARD, Repair, State, split

TRIES = 3           # how often it is repaired before the user is asked
SAME = 3600         # seconds in which something that breaks again is still the same repair
PAUSE, LONGEST = 30, 1800       # seconds until a model that did not answer is asked again. It doubles each time
KEEP = 10           # how many repairs can still be read

START = "{name} is broken, and has been for {seconds} seconds. Repair it. This is what novum knows:\n\n{problems}\n\n{before}"
STILL = "It is not repaired. This is wrong now:\n\n{problems}\n\nIf it works, and is only still on the list, take it off with `log --fixed ID`."
BROKE = "It worked, but now it is broken again:\n\n{problems}"


class Work:
    def __init__(self, file: Path, look: Look, agent: Agent, chats: Chats, model: Model, before: Before, background: Path,
                 prepare: Callable[[], None], quiet: float) -> None:
        """file is what novum and Chat read about the repairs, as {"box": what the page shows or null, "working": what is being repaired}. before keeps
        the files as they were, and background has a note for each command of the agent that still runs. prepare() is called before the model is asked.
        quiet is for how many seconds something is broken before the page says so. Most is repaired by then."""
        self._calm = quiet / 6      # seconds until it is repaired, because whoever is changing it may not be done
        self._unsettled = quiet / 9     # seconds after the agent stopped in which a problem can still go away
        self._settled = quiet / 22      # seconds without a problem after which it is repaired
        self._file, self._look, self._agent, self._chats, self._model = file, look, agent, chats, model
        self._before, self._background, self._prepare, self._quiet = before, background, prepare, quiet
        self._lock = threading.Lock()
        self._since: dict[str, float] = {}          # what is broken -> since when
        self._gone: dict[str, float] = {}           # what was broken -> since when nothing is wrong with it
        self._open: dict[str, Repair] = {}          # the repairs that are not done
        self._done: dict[str, Repair] = {}
        self._written = ""

    def forever(self) -> None:
        while True:
            try:
                with self._lock:
                    self._step(time.time())
            except Exception:       # such as a disk that is full. Without repair nobody would repair that
                traceback.print_exc()
                time.sleep(10)
            time.sleep(0.5)

    def say(self, what: str, text: str) -> bool:
        """Something from the user about one that is being repaired. False if it is not."""
        with self._lock:
            one = self._open.get(what)
            if not one or not one.chat:
                return False
            one.tries, one.asked, one.answers, one.hidden, one.state = 0, "" if text == AGAIN else text, [], False, State.WORKING
            one.before, one.said, one.heard, one.waits = split(self._last_said(one))[0], HEARD, True, False
            self._use_model(one)
            self._agent.say(one.chat, text)
            return True

    def hide(self, what: str) -> None:
        """Until there is a question about it."""
        with self._lock:
            if one := self._open.get(what) or self._done.get(what):
                one.hidden, one.waits = True, False

    def _step(self, now: float) -> None:
        found = self._look.now()
        for what in found:
            self._since.setdefault(what, now)
            self._gone.pop(what, None)
        for what, one in self._open.items():
            if what in found:
                one.broken = found[what]
            self._follow(one, what in found, now)
        for what in [w for w in self._since if w not in found]:
            doing = self._open.get(what)
            if now - self._gone.setdefault(what, now) > self._settled and not self._works(doing) and not (doing and doing.waits):
                self._end(what, now)
        if new := self._next(found, now):
            self._begin(found[new], now)
        self._write(now)

    def _works(self, one: Repair | None) -> bool:
        """If its agent is doing something, or waits for a command that it started."""
        return one is not None and one.chat != "" and (self._agent.running(one.chat) or any(one.chat in f.read_text() for f in self._background.glob("*.job")))

    def _next(self, found: dict[str, Broken], now: float) -> str | None:
        """What to repair now. Only one at a time, but nothing keeps Chat waiting."""
        busy = any(r.state is State.WORKING for r in self._open.values())
        new = [w for w in sorted(found, key=lambda w: (w != CHAT, self._since[w])) if w not in self._open and now - self._since[w] > (self._calm / 3 if w == CHAT else self._calm)]      # without Chat the user can do nothing
        for what in new:
            if not found[what].can_be_repaired:
                return what
            if (not busy or what == CHAT) and not (self._chat_can_run(found) and self._look.chat_works()):
                return what
        return None

    def _chat_can_run(self, found: dict[str, Broken]) -> bool:
        return not (CHAT in found and found[CHAT].stopped)

    def _begin(self, broken: Broken, now: float) -> None:
        since, old = self._since[broken.what], self._done.pop(broken.what, None)
        if not broken.can_be_repaired:
            self._open[broken.what] = Repair(broken, since, state=State.FAILED, said="Only the part of Novum that keeps your secrets can do that. Start Novum again. If that does not help, look in its log.")
            return
        problems = "\n\n".join(broken.problems)
        if old and now - old.ended < SAME:      # it goes on where it was, so that it does not do the same again and again
            one = Repair(broken, since, chat=old.chat, tries=old.tries + 1)
            text = BROKE.format(problems=problems)
            self._before.keep(broken.what, anew=False)
        else:
            one = Repair(broken, since, chat=f"{time.strftime('%Y%m%d%H%M%S')}-{time.time_ns() % 1_000_000:06}")
            kept = self._before.keep(broken.what, anew=True)
            text = START.format(name=broken.name[0].upper() + broken.name[1:], seconds=round(now - since), problems=problems,
                                before=f"The files as they are now are kept in {kept}, so that you can put one back." if kept else "").strip()
        self._open[broken.what] = one
        if one.tries >= TRIES:
            return self._give_up(one)
        for chat in [c for c in self._chats.ids() if c not in {r.chat for r in self._open.values()}][KEEP:]:
            self._chats.delete(chat)
        print(f"repairing {broken.what} in {self._chats.file(one.chat)}", flush=True)
        self._use_model(one)
        self._agent.say(one.chat, text)

    def _follow(self, one: Repair, is_broken: bool, now: float) -> None:
        """See how a repair is doing, and what comes next."""
        if one.state is State.WAITING:
            if now - one.ended > one.pause or self._model.now() != self._model.now(one.chat):      # the user picked another one
                one.state = State.WORKING
                self._use_model(one)
                self._agent.again(one.chat)
            return
        if one.state is not State.WORKING:
            return
        said, answers = split(self._last_said(one))
        if said and said not in (one.said, one.before):
            one.said, one.asked, one.before = said, "", ""
        if self._works(one):
            one.ended = 0
            return
        if wrong := self._agent.error(one.chat):
            one.state, one.ended, one.pause = State.WAITING, now, min(2 * one.pause or PAUSE, LONGEST)
            one.said = wrong.split("\n")[0]
            return
        one.ended, one.pause = one.ended or now, 0
        if answers:
            one.state, one.answers, one.hidden, one.waits = State.ASKING, answers, False, not is_broken
        elif is_broken and now - one.ended > self._unsettled:
            one.tries, one.ended = one.tries + 1, 0
            if one.tries >= TRIES:
                return self._give_up(one)
            self._agent.say(one.chat, STILL.format(problems="\n\n".join(one.broken.problems)))
        elif is_broken:
            self._look.call(one.broken)

    def _give_up(self, one: Repair) -> None:
        print(f"could not repair {one.broken.what} in {TRIES} tries", flush=True)
        one.state, one.answers, one.hidden = State.FAILED, [AGAIN], False

    def _use_model(self, one: Repair) -> None:
        """The one that is picked for repairs now, also if the repair began with another."""
        self._prepare()
        self._chats.note(one.chat, provider="", model="")

    def _last_said(self, one: Repair) -> str:
        """Its last text since somebody told it something, or else what its last command is for."""
        why = ""
        try:
            messages = self._chats.read(one.chat)
        except DamagedError:        # the agent says so as its error
            return ""
        for m in reversed(messages):
            if m["role"] == "user":
                break
            if m["role"] == "assistant":
                if text := str(m.get("content") or "").strip():
                    return text
                for call in m.get("tool_calls") or []:
                    why = why or str((call["function"].get("arguments") or {}).get("why") or "")
        return why

    def _end(self, what: str, now: float) -> None:
        del self._since[what], self._gone[what]
        if one := self._open.pop(what, None):
            one.ended, one.said, one.state = now, split(self._last_said(one))[0] or one.said, State.DONE     # it can have stopped only just now
            self._done[what] = one
            print(f"{what} works again. {' '.join(one.said.split())}", flush=True)

    def _write(self, now: float) -> None:
        shown = sorted((r for r in [*self._open.values(), *self._done.values()] if r.shows(now, self._quiet)), key=lambda r: (r.broken.what != CHAT or r.state is State.DONE, r.state is not State.ASKING, r.state is not State.DONE, r.since))
        text = json.dumps({"box": shown[0].box() if shown else None, "working": [r.broken.what for r in self._open.values() if r.state is State.WORKING]})
        if text != self._written or not self._file.exists():
            self._file.parent.mkdir(parents=True, exist_ok=True)
            new = self._file.with_name(f".{self._file.name}")       # so that nobody reads half of it
            new.write_text(text)
            new.replace(self._file)
            self._written = text
