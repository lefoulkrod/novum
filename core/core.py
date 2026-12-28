"""The core of novum. It serves a page with windows, runs the agent's apps, and can start again with only what shipped. The agent cannot change
it. Everything else is an app or a tool, also the chat and the agent itself, and the agent can replace those.

This file reads the settings and connects the packages in novum/. They read no settings themselves."""
import os
import sys
import threading
import time
from pathlib import Path

CORE, HOME, RUN = Path(__file__).resolve().parent, Path("/root"), Path("/run/novum")
sys.path.insert(0, str(CORE))

from novum.apps import Apps, Runner
from novum.layout import Layout
from novum.problems import Problems
from novum.programs import Programs
from novum.recovery import Recovery
from novum.web import Site, page_server, views_server

APPS, TOOLS = HOME / "apps", HOME / "tools"
ASKED = 75          # tells start.sh that the core did not stop by itself


def make_folder(folder: Path, problems: Problems) -> None:
    """A file with that name is moved aside, so that it cannot stop novum."""
    if folder.exists() and not folder.is_dir():
        aside = folder.with_name(f"{folder.name}.{int(time.time())}")
        folder.rename(aside)
        problems.set(str(folder), f"it was a file and must be a folder, so it was moved to {aside}")
    folder.mkdir(parents=True, exist_ok=True)


def main() -> None:
    RUN.mkdir(parents=True, exist_ok=True)
    problems = Problems(RUN / "problems.json")
    # A moment later, so that whoever asked for it still gets an answer
    recovery = Recovery(HOME / "recovery", problems, lambda: threading.Timer(0.3, os._exit, [ASKED]).start())
    normal = recovery.why is None
    if normal:
        for folder in (APPS, TOOLS):
            make_folder(folder, problems)
    path = [str(TOOLS)] * normal + [str(CORE / "tools"), os.environ["PATH"]]
    programs = Programs({**os.environ, "PATH": ":".join(path), **({} if normal else {"NOVUM_RECOVERY": "1"})})
    apps = Apps(CORE / "apps", APPS if normal else None, TOOLS)
    runner = Runner(apps, RUN, programs, problems)
    place = HOME if normal else RUN         # in recovery mode the layout and the style are the first ones too
    if not normal:
        (RUN / "layout.json").unlink(missing_ok=True)
    layout = Layout(place / "layout.json", place / "style.css", CORE / "layout.json", apps)
    site = Site(CORE, apps, runner, layout, programs, problems, recovery)

    try:
        layout.create()
    except OSError as e:
        problems.set(str(layout.file), str(e))
    page = page_server(4100, site)
    threading.Thread(target=views_server(4109, site).serve_forever, daemon=True).start()
    threading.Thread(target=runner.keep_running, args=(site.look,), daemon=True).start()
    print("novum is on port 4100" + ("" if normal else ", in recovery mode"), flush=True)
    page.serve_forever()


if __name__ == "__main__":
    main()
