import contextlib
import json
import re
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

CHAT = "apps/Chat"
MINE = "apps/repair"
LAYOUT, LOOK, TOOLS, SECRETS = "layout", "look", "tools", "secrets"
WAIT = 5            # seconds for an app to answer
HANGS = 3           # how many times in a row Chat does not answer when it hangs


@dataclass
class Broken:
    """One thing that is broken, with all that is wrong with it."""
    what: str           # apps/<name>, layout, look, tools or secrets
    stopped: bool = False       # if it does not run at all
    problems: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        """What the user calls it."""
        return {LAYOUT: "the layout", LOOK: "the look", TOOLS: "a tool of your agent", SECRETS: "your secrets"}.get(self.what) or f"the {self.what.partition('/')[2]} app"

    @property
    def can_be_repaired(self) -> bool:
        return self.what != SECRETS     # they are in another container, out of reach


class Look:
    def __init__(self, file: Path, apps: str, every: float) -> None:
        """file is the list of what is wrong that novum keeps, and apps the address that the APIs of all apps are under. Chat is asked every so many
        seconds if it hangs."""
        self._file, self._apps, self._every = file, apps, every
        self._silent = 0        # how often Chat did not answer in a row

    def now(self) -> dict[str, Broken]:
        """All that is broken, by what it is."""
        found: dict[str, Broken] = {}
        try:
            problems = list(json.loads(self._file.read_text()))
        except (OSError, ValueError, TypeError):
            return found
        for p in problems:
            if what := _what(p):
                one = found.setdefault(what, Broken(what))
                one.stopped |= bool(re.fullmatch(r"apps/[^/]+/(start|install|api)", p["in"]))
                one.problems.append(f"Problem {p['id']} in {p['in']}: {p['problem']}")
        if self._silent >= HANGS and CHAT not in found:
            found[CHAT] = Broken(CHAT, stopped=True, problems=[f"Chat runs, but it did not answer {self._silent} times in a row, each time for {WAIT} seconds. This is not on the list of problems."])
        return found

    def watch_chat(self) -> None:
        """For ever. Novum sees when Chat ends, but not when it hangs."""
        while True:
            time.sleep(self._every)
            try:
                self._get(f"{CHAT}/api/chats")
                self._silent = 0
            except TimeoutError:
                self._silent += 1
            except OSError:     # it does not run, which is on the list
                self._silent = 0

    def chat_works(self) -> bool:
        """If the agent works in a chat now. It is told what is wrong and may be repairing it, or still be making what is broken."""
        try:
            return any(c["running"] for c in json.loads(self._get(f"{CHAT}/api/chats")))
        except (OSError, ValueError, LookupError, TypeError):       # then it can repair nothing
            return False

    def call(self, broken: Broken) -> None:
        """Call an app that did not answer once more. Novum takes that off the list only when somebody gets an answer."""
        if any(f" in {broken.what}/api: " in p for p in broken.problems):
            with contextlib.suppress(OSError):
                self._get(f"{broken.what}/api/")

    def _get(self, path: str) -> bytes:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"{self._apps}/{quote(path.removeprefix('apps/'))}", timeout=WAIT) as r:
            return bytes(r.read())


def _what(problem: dict[str, Any]) -> str | None:
    """What a problem is of. None if there is nothing to repair."""
    place, text = str(problem["in"]), str(problem["problem"])
    if place == CHAT and text.startswith("the last turn:") and "in Chat itself" not in text:
        return None         # the model did not answer in a chat, which that chat shows
    if place.endswith("/start") and text.startswith("failed ") and "not started again" not in text:
        return None         # it runs again already, or is about to
    if place.startswith("apps/"):
        what = "/".join(place.removesuffix(" in the browser").split("/")[:2])
        return None if what == MINE else what
    if place.endswith("/layout.json"):
        return LAYOUT
    if place.endswith("/look.json"):
        return LOOK
    return {"agent": TOOLS, "secrets": SECRETS}.get(place)
