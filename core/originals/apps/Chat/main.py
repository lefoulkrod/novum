"""Chat: an agent with a shell, its conversations, and an API for its views. It is an ordinary app, and the
agent can change all of it. What it saves is in data: the chats, what each step cost, which commands run in the
background, and the setting of the model.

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
from chat.programs import Programs

BEGIN = "Novum started in recovery mode by itself. Find out what is wrong, repair it, and tell the user what it was."


def make_folder(folder: Path) -> None:
    """A file with that name is moved aside, so that it cannot stop the agent."""
    if folder.exists() and not folder.is_dir():
        folder.rename(folder.with_name(f"{folder.name}.{int(time.time())}"))
    folder.mkdir(parents=True, exist_ok=True)


def main() -> None:
    recovery = os.environ.get("NOVUM_RECOVERY")     # "user" if the user started it, or "repair". This file is the original then, and so are the tools
    originals = CORE / "originals" / "tools"
    tools = originals if recovery else HOME / "tools"
    folders = [DATA / "chats"] if recovery else [DATA / "chats", APP / "plugins", tools]

    def make_folders() -> None:
        for folder in folders:
            make_folder(folder)

    make_folders()
    # Not what is only for this program. Without it, a copy that the agent tries leaves the chats of this one alone.
    programs = Programs({k: v for k, v in os.environ.items() if k not in ("NOVUM_APP", "NOVUM_SOCKET", "NOVUM_DATA")})
    chats = Chats(DATA / "chats", DATA / "steps.jsonl")
    plugins = Plugins(APP / "plugins", RUN / "internal" / "agent", programs)
    model = Model(DATA / "model.json", ("model-ollama", os.environ.get("MODEL", "")), tools, originals, programs)
    shell = Shell(tools / "shell", CORE / "tools" / "recovery", HOME, DATA / "background", bool(recovery), programs)
    briefing = Briefing([CORE / "help" / "start-here.md", APP / "prompt.md"], RUN / "problems.json", Tools(tools), plugins, chats, model)
    agent = Agent(chats, model, shell, briefing, plugins, make_folders)
    if "NOVUM_APP" in os.environ:
        agent.resume()
    if recovery == "repair" and not chats.ids():
        agent.wake("Recovery", BEGIN)
    api_server(Path(os.environ["NOVUM_SOCKET"]), chats, agent, model).serve_forever()


if __name__ == "__main__":
    main()
