from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from repair.broken import CHAT, Broken

AGAIN = "Try again"
HEARD = "OK, I'm on it."


class State(Enum):
    WORKING = "Novum is repairing {}"
    ASKING = "Novum has a question about {}"
    WAITING = "Novum cannot repair {} yet"      # there is no answer from the model
    FAILED = "Novum could not repair {}"
    DONE = "{} works again"


@dataclass
class Repair:
    """The repair of one thing."""
    broken: Broken
    since: float                        # when it broke
    chat: str = ""                      # where the agent works on it
    state: State = State.WORKING
    tries: int = 0                      # how often it was thought to be repaired, and was not
    ended: float = 0                    # when the agent was last seen to stop, or the whole repair did
    pause: float = 0                    # seconds until the model is asked again
    said: str = ""                      # what the agent wrote last
    answers: list[str] = field(default_factory=list)       # those that the user can press
    asked: str = ""                     # what the user said, until there is an answer
    before: str = ""                    # what the agent had written last when they said it
    heard: bool = False                 # the user said something, so they want to know how it goes on
    waits: bool = False                 # there is a question, though nothing is wrong any more
    hidden: bool = False                # the user does not want to see it

    def shows(self, now: float, quiet: float) -> bool:
        """After it was broken for quiet seconds. At once if the user has to do something, or cannot use the chat. Who said something sees all of it,
        and for a while that it works again."""
        if self.state is State.DONE:
            return self.heard and not self.hidden and now - self.ended < quiet / 3
        cannot_chat = self.broken.what == CHAT and self.broken.stopped
        return not self.hidden and (self.state in (State.ASKING, State.FAILED) or self.heard or cannot_chat or now - self.since > quiet)

    def box(self) -> dict[str, Any]:
        """What the page shows. All but says is from novum itself, so it is there without a model too."""
        title = self.state.value.format(self.broken.name)
        return {"what": self.broken.what, "title": title[0].upper() + title[1:], "happened": "It stopped working" if self.broken.stopped else "Something in it went wrong",
                "since": self.since, "says": self.said, "answers": self.answers, "asked": self.asked, "model": self.state is State.WAITING, "talk": self.chat != "" and self.state is not State.DONE, "wrong": "\n\n".join(self.broken.problems)}


def split(text: str) -> tuple[str, list[str]]:
    """What the agent wrote, without the answers at the end of it, and those."""
    lines = text.strip().split("\n")
    answers: list[str] = []
    while lines and (lines[-1].startswith("> ") or not lines[-1].strip()):
        if last := lines.pop()[2:].strip():
            answers.insert(0, last)
    return "\n".join(lines).strip(), answers
