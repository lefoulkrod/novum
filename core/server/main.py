"""The core of novum. It serves a page with windows, runs the agent's apps, and can start again with only what is built in. The agent cannot change
it. Everything else is an app or a tool, also the chat and the agent itself. The built-in ones are in built-in/, and run from there. When the agent
has its own version of one, that runs instead.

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
from server.recovery import Recovery
from server.trust import trust
from server.watch import Watch
from server.web import Site, page_server, views_server

APPS, TOOLS, PROVIDERS, LOOKS, BUILT_IN, UI = HOME / "apps", HOME / "tools", HOME / "providers", HOME / "looks", CORE / "built-in", CORE / "ui"
USER = "agent"       # who the agent's programs run as. The core is root, so that they cannot stop or change it by accident
INTERNAL = RUN / "internal"          # what only novum itself needs
SHARED = INTERNAL / "agent"          # what the agent's programs write for novum, such as their sockets. Chat knows this place too
RECOVERY = INTERNAL / "recovery"     # if it is on, and what is saved there
CERTIFICATE = Path("/secrets/certificate.pem")     # of the secrets container, which puts the real secrets in what programs send
ASKED = 75          # tells launcher.sh that the core did not stop by itself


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
    # A moment later, so that whoever asked for it still gets an answer
    recovery = Recovery(RECOVERY / "on", HOME, problems, logs, lambda: threading.Timer(1, os._exit, [ASKED]).start())
    try:
        trust(CERTIFICATE)
    except OSError as e:
        problems.set("secrets", f"programs do not trust the secrets container, so what `secrets` lists does not work. {e}")
    normal = not recovery.on
    if normal:
        for folder in (APPS, TOOLS, PROVIDERS, LOOKS):
            make_agent_folder(folder, problems)
        tools, env = [TOOLS, BUILT_IN / "tools"], {}
        apps = Apps(BUILT_IN / "apps", APPS, tools, lambda name: APPS / name / "data", watch)
    else:       # only what is built in runs, and what it saves is kept apart. Nothing in the agent's home is loaded or changed
        tools, env = [BUILT_IN / "tools"], {"NOVUM_RECOVERY": "1"}
        apps = Apps(BUILT_IN / "apps", None, tools, lambda name: RECOVERY / recovery.id / name, watch)
    for folder in [SHARED] if normal else [SHARED, RECOVERY / recovery.id]:
        make_folder(folder)
        shutil.chown(folder, USER, USER)
    programs = Programs(USER, {**os.environ, "PATH": ":".join([*map(str, tools), str(CORE / "tools"), os.environ["PATH"]]), **env})
    providers = Providers(BUILT_IN / "providers", PROVIDERS if normal else None, HOME / "model.json", programs)
    installs = Installs(apps, INTERNAL / "install", programs, problems, logs)
    runner = Runner(apps, installs, INTERNAL, SHARED, programs, problems, logs)
    place = HOME if normal else RECOVERY        # in recovery mode the layout and the style are the first ones too
    if not normal:
        (RECOVERY / "layout.json").unlink(missing_ok=True)
    looks = Looks(place / "look.json", UI / "novum.css", "slate", UI / "looks", LOOKS if normal else None)
    layout = Layout(place / "layout.json", place / "style.css", looks.file, UI / "layout.json", apps)
    site = Site(UI, release(), apps, installs, runner, layout, looks, programs, providers, problems, logs, recovery, watch)
    for folder in (place, RUN, LOOKS):  # the layout and the style, the problems, and the agent's looks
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
    logs.say("novum started" + ("" if normal else " in recovery mode"))
    page.serve_forever()


if __name__ == "__main__":
    main()
