"""Chat: an agent with a shell, its conversations, and an API for its views. It is an ordinary app. The agent can
have its own version, in which it can change all of it. What it saves is in data: the chats, what each step cost,
the files the user sent, which commands run in the background, and the plugins of the agent. Every version of
Chat uses the same data.

This file reads the settings and connects the packages in chat/. They read no settings themselves."""
import os
import sys
import time
from pathlib import Path

APP, HOME, RUN, CORE = Path(__file__).resolve().parent, Path("/home/agent"), Path("/run/novum"), Path("/core")
DATA = Path(os.environ.get("NOVUM_DATA", APP / "data"))
sys.path.insert(0, str(APP))

from chat.agent import Agent, Briefing, Shell
from chat.api import api_server
from chat.chats import Chats
from chat.model import Model
from chat.plugins import Plugins, Tools
from chat.problems import Problems
from chat.programs import Programs


def make_folder(folder: Path) -> None:
    """A file with that name is moved aside, so that it cannot stop the agent."""
    if folder.exists() and not folder.is_dir():
        folder.rename(folder.with_name(f"{folder.name}.{int(time.time())}"))
    folder.mkdir(parents=True, exist_ok=True)


def main() -> None:
    own_tools = None if "NOVUM_RECOVERY" in os.environ else HOME / "tools"      # nothing in the agent's home is used then
    tools = Tools(own_tools, CORE / "built-in" / "tools", CORE / "tools")
    own_providers = own_tools and HOME / "providers"
    folders = [DATA / "chats", DATA / "plugins", *(f for f in (own_tools, own_providers) if f)]

    def make_folders() -> None:
        for folder in folders:
            make_folder(folder)

    make_folders()
    # Not what is only for this program and its plugins. Without it, a copy that the agent tries leaves the chats of this one alone.
    programs = Programs({k: v for k, v in os.environ.items() if k not in ("NOVUM_APP", "NOVUM_SOCKET", "NOVUM_DATA")})
    own = {k: v for k, v in os.environ.items() if k == "NOVUM_APP"}      # what these log is of this app
    problems = Problems(CORE / "tools" / "log", RUN / "problems.json", programs, own)
    chats = Chats(DATA / "chats", DATA / "files", DATA / "steps.jsonl", problems)
    plugins = Plugins(DATA / "plugins", RUN / "internal" / "agent", programs, own, problems)
    model = Model(HOME / "model.json", chats, Tools(own_providers, CORE / "built-in" / "providers"), programs, problems)
    shell = Shell(tools, HOME, DATA / "background", programs)
    briefing = Briefing([CORE / "help" / "start-here.md", APP / "prompt.md"], tools, plugins, problems)
    agent = Agent(chats, model, shell, briefing, plugins, problems, make_folders)
    if "NOVUM_APP" in os.environ:
        agent.resume()
    api_server(Path(os.environ["NOVUM_SOCKET"]), chats, agent, model, problems).serve_forever()


if __name__ == "__main__":
    main()
