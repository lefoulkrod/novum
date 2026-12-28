"""Chat: an agent with a shell, its conversations, and an API for its views. It is an ordinary app. To change it, copy the folder to
/root/apps/Chat and change the copy.

This file reads the settings and connects the packages in chat/. They read no settings themselves."""
import os
import sys
import time
from pathlib import Path

APP, HOME, RUN, TOOLS = Path(__file__).resolve().parent, Path("/root"), Path("/run/novum"), Path("/core/tools")
sys.path.insert(0, str(APP))

from chat.agent import Agent, Briefing, Shell
from chat.api import api_server
from chat.chats import Chats
from chat.model import Model
from chat.plugins import Plugins, Tools
from chat.programs import Programs

NOTHING = RUN / "nothing"       # in recovery mode, the agent's own tools and plugins are looked for here


def make_folder(folder: Path) -> None:
    """A file with that name is moved aside, so that it cannot stop the agent."""
    if folder.exists() and not folder.is_dir():
        folder.rename(folder.with_name(f"{folder.name}.{int(time.time())}"))
    folder.mkdir(parents=True, exist_ok=True)


def main() -> None:
    recovery = "NOVUM_RECOVERY" in os.environ
    tools, plugin_folder = (NOTHING, NOTHING) if recovery else (HOME / "tools", HOME / "plugins")
    folders = [HOME / "chats", tools, plugin_folder]

    def make_folders() -> None:
        for folder in folders:
            make_folder(folder)

    make_folders()
    # Not what is only for this program. Without it, a copy that the agent tries leaves the chats of this one alone.
    programs = Programs({k: v for k, v in os.environ.items() if k not in ("NOVUM_APP", "NOVUM_SOCKET")})
    chats = Chats(HOME / "chats", HOME / "steps.jsonl")
    plugins = Plugins(plugin_folder, RUN, programs)
    # Which model answers. In recovery mode it is not the agent's setting, and a pick there leaves that alone.
    model = Model((RUN if recovery else HOME) / "chat.json", ("model-ollama", os.environ.get("MODEL", "")), TOOLS, tools, programs)
    shell = Shell(TOOLS / "shell", TOOLS / "recovery", HOME, HOME / "output", recovery, programs)
    briefing = Briefing(APP / "prompt.md", RUN / "problems.json", Tools(tools), plugins, chats, model)
    agent = Agent(chats, model, shell, briefing, plugins, make_folders)
    if "NOVUM_APP" in os.environ:
        agent.resume()
    api_server(Path(os.environ["NOVUM_SOCKET"]), chats, agent, model).serve_forever()


if __name__ == "__main__":
    main()
