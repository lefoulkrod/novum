"""The core of novum: a loop that gives a model a shell, and a page. The agent cannot change it, but it can add tools,
views, startup programs and plugins, which are files in /root. None of them can break the loop.

This file reads the settings and connects the packages in novum/. They read no settings themselves."""
import os
import sys
import threading
from pathlib import Path

CORE, HOME, RUN = Path(__file__).resolve().parent, Path("/root"), Path("/run/novum")
sys.path.insert(0, str(CORE))

from novum.agent import Agent, Briefing, Shell
from novum.chats import Chats
from novum.extensions import Plugins, Startup, Tools
from novum.model import Model
from novum.programs import Programs
from novum.views import Layout, Views
from novum.web import Site, page_server, views_server

CHATS, OUTPUT, TOOLS = HOME / "chats", HOME / "output", HOME / "tools"
VIEWS, STARTUP, PLUGINS = HOME / "views", HOME / "startup", HOME / "plugins"


def make_folders() -> None:
    for d in (CHATS, OUTPUT, TOOLS, VIEWS, STARTUP, PLUGINS, RUN):
        d.mkdir(parents=True, exist_ok=True)


def main() -> None:
    make_folders()
    programs = Programs({**os.environ, "PATH": f"{TOOLS}:{os.environ['PATH']}"})
    chats = Chats(CHATS, HOME / "steps.jsonl")
    plugins = Plugins(PLUGINS, RUN, programs)
    startup = Startup(STARTUP, HOME, RUN, programs)
    views = Views(VIEWS, CORE / "views", TOOLS)
    layout = Layout(HOME / "layout.json", HOME / "style.css", views)
    briefing = Briefing(CORE / "prompt.md", Tools(TOOLS), plugins, startup, views, layout)
    agent = Agent(chats, Model(os.environ["OLLAMA_URL"], os.environ["MODEL"]), Shell(HOME, OUTPUT, [TOOLS, CORE / "bin"], programs),
                  briefing, plugins, programs, make_folders)
    site = Site(CORE, chats, agent, views, layout, programs)

    layout.create()
    page = page_server(4100, site)
    threading.Thread(target=views_server(4109, site).serve_forever, daemon=True).start()
    threading.Thread(target=startup.run, daemon=True).start()
    agent.resume()
    print("chat is on port 4100", flush=True)
    page.serve_forever()


if __name__ == "__main__":
    main()
