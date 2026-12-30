"""Repair: an agent that repairs what is broken in novum while nobody in a chat does. It is an app that comes with novum, but the agent cannot have its
own version of it, so that it works when all else is broken. It runs with the loop of the built-in Chat, only the built-in tools, and nothing of what
the agent made but the providers of models. What it saves is in data: a chat for each repair, the files as they were before, and the model it uses.

This file reads the settings and connects the packages beside it. They read no settings themselves."""
import os
import shutil
import sys
import threading
from pathlib import Path

CORE, HOME, RUN = Path(__file__).resolve().parents[1], Path("/home/agent"), Path("/run/novum")
DATA, BUILT_IN = Path(os.environ["NOVUM_DATA"]), CORE / "built-in"
sys.path[:0] = [str(CORE), str(BUILT_IN / "apps" / "Chat")]

from chat.agent import Agent, Briefing, Shell
from chat.chats import Chats
from chat.model import Model
from chat.plugins import Plugins, Tools
from chat.problems import Problems
from chat.programs import Programs

from repair.api import api_server
from repair.broken import Look
from repair.work import Before, Work

APPS = "http://127.0.0.1:4100/apps"
QUIET = float(os.environ.get("NOVUM_QUIET") or 180)      # seconds
NOTHING = Path("/bin/true")     # a command that does nothing


def main() -> None:
    model_file, background = DATA / "model.json", DATA / "background"

    def prepare() -> None:
        (DATA / "chats").mkdir(parents=True, exist_ok=True)
        if not model_file.exists() and (HOME / "model.json").is_file():     # setup writes both, but it was picked before that
            shutil.copyfile(HOME / "model.json", model_file)

    prepare()
    shutil.rmtree(background, ignore_errors=True)       # a restart ends the repairs, and they begin anew
    path = [p for p in os.environ["PATH"].split(":") if not Path(p).is_relative_to(HOME)]
    programs = Programs({**{k: v for k, v in os.environ.items() if k not in ("NOVUM_APP", "NOVUM_SOCKET", "NOVUM_DATA")}, "PATH": ":".join(path), "NOVUM_BUILT_IN": "1"})
    # What goes wrong in the loop itself is not on the list of problems. The box says it
    problems = Problems(NOTHING, RUN / "problems.json", programs, {})
    chats = Chats(DATA / "chats", DATA / "files", DATA / "steps.jsonl", problems)
    tools, plugins = Tools(None, BUILT_IN / "tools"), Plugins(DATA / "plugins", DATA, programs, {}, problems)
    model = Model(model_file, chats, Tools(HOME / "providers", BUILT_IN / "providers"), programs, problems)
    briefing = Briefing([CORE / "help" / "start-here.md", CORE / "repair" / "prompt.md"], tools, plugins, problems)
    agent = Agent(chats, model, Shell(tools, HOME, background, programs, problems), briefing, plugins, problems, prepare)
    look = Look(RUN / "problems.json", APPS)
    work = Work(DATA / "now.json", look, agent, chats, model, Before(HOME, DATA / "before"), background, prepare, QUIET)
    for loop in (work.forever, look.watch_chat):
        threading.Thread(target=loop, daemon=True).start()
    api_server(Path(os.environ["NOVUM_SOCKET"]), work).serve_forever()


if __name__ == "__main__":
    main()
