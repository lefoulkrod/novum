"""The core of novum. It serves a page with windows, and runs the agent's apps. The agent cannot change it. Everything else is an app or a tool, also
the chat and the agent itself. The built-in ones are in built-in/, and run from there. When the agent has its own version of one, that runs instead.
Only repair/ it cannot have its own version of, because that repairs all the others.

This file reads the settings and connects the packages beside it. They read no settings themselves."""
import hashlib
import os
import shutil
import sys
import threading
import time
from pathlib import Path

CORE, HOME, RUN = Path(__file__).resolve().parents[1], Path("/home/agent"), Path("/run/novum")       # launcher.sh knows the places in RUN too
sys.path.insert(0, str(CORE))

from server.apps import Apps, Installs, Runner
from server.files import make_folder
from server.layout import Layout, Looks
from server.logs import Logs
from server.problems import Problems
from server.programs import Programs
from server.providers import Providers
from server.trust import trust
from server.watch import Watch
from server.web import Site, page_server, views_server

APPS, TOOLS, PROVIDERS, LOOKS, BUILT_IN, UI = HOME / "apps", HOME / "tools", HOME / "providers", HOME / "looks", CORE / "built-in", CORE / "ui"
REPAIR = CORE / "repair"
USER = "agent"       # who the agent's programs run as. The core is root, so that they cannot stop or change it by accident
INTERNAL = RUN / "internal"          # what only novum itself needs
SHARED = INTERNAL / "agent"          # what the agent's programs write for novum, such as their sockets. Chat knows this place too
CERTIFICATE = Path("/secrets/certificate.pem")     # of the secrets container, which puts the real secrets in what programs send


def make_agent_folder(folder: Path, problems: Problems) -> None:
    """Anything else with that name is moved aside, so that it cannot stop novum. It can be a file, or a link to nothing."""
    if os.path.lexists(folder) and not folder.is_dir():
        aside = folder.with_name(f"{folder.name}.{int(time.time())}")
        folder.rename(aside)
        problems.set(str(folder), f"it was not a folder and must be one, so it was moved to {aside}")
    make_folder(folder)


def release() -> str:
    """Another one when the core is of another version. A page that is still open then loads again."""
    files = [*UI.rglob("*.*"), *(CORE / "server").rglob("*.py")]
    return hashlib.sha256(b"".join(f.read_bytes() for f in sorted(files) if f.is_file())).hexdigest()[:16]


def main() -> None:
    INTERNAL.mkdir(parents=True, exist_ok=True)
    logs = Logs(RUN / "logs", INTERNAL / "pipes")
    problems, watch = Problems(RUN / "problems.json", logs), Watch()
    try:
        trust(CERTIFICATE)
    except OSError as e:
        problems.set("secrets", f"programs do not trust the secrets container, so what `secrets` lists does not work. {e}")
    for folder in (APPS, TOOLS, PROVIDERS, LOOKS):
        make_agent_folder(folder, problems)
    tools = [TOOLS, BUILT_IN / "tools"]
    apps = Apps(BUILT_IN / "apps", APPS, REPAIR, tools, watch)
    repairs = apps.data(REPAIR.name)
    make_folder(repairs)
    make_folder(SHARED)
    shutil.chown(SHARED, USER, USER)
    programs = Programs(USER, {**os.environ, "PATH": ":".join([*map(str, tools), str(CORE / "tools"), os.environ["PATH"]])})
    providers = Providers(BUILT_IN / "providers", PROVIDERS, (HOME / "model.json", repairs / "model.json"), programs)
    installs = Installs(apps, INTERNAL / "install", programs, problems, logs)
    runner = Runner(apps, installs, INTERNAL, SHARED, programs, problems, logs)
    looks = Looks(HOME / "look.json", UI / "novum.css", "slate", UI / "looks", LOOKS)
    layout = Layout(HOME / "layout.json", HOME / "style.css", looks.file, UI / "layout.json", apps)
    site = Site(UI, release(), apps, installs, runner, layout, looks, programs, providers, problems, logs, repairs / "now.json", watch)
    for folder in (HOME, RUN, LOOKS, repairs):       # the layout and the style, the problems, the agent's looks, and what is being repaired
        watch.add(folder)

    def look() -> None:
        logs.cut()
        site.look()
        try:
            installs.look()
            problems.set("install", None)
        except OSError as e:
            problems.set("install", f"what apps need cannot be installed. {e}")

    try:
        layout.create()
    except OSError as e:
        problems.set(str(layout.file), str(e))
    look()
    page = page_server(4100, site)
    threading.Thread(target=views_server(4109, site).serve_forever, daemon=True).start()
    threading.Thread(target=runner.keep_running, args=(look,), daemon=True).start()
    logs.say("novum started")
    page.serve_forever()


if __name__ == "__main__":
    main()
