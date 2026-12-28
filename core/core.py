"""The core of novum. It serves a page with windows, runs the agent's apps, and can start again with only the originals. The agent cannot change
it. Everything else is an app or a tool, also the chat and the agent itself. The originals of those are in originals/. The agent runs and edits a copy.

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
from novum.originals import Originals
from novum.problems import Problems
from novum.programs import Programs
from novum.recovery import Recovery
from novum.web import Site, page_server, views_server

APPS, TOOLS, ORIGINALS = HOME / "apps", HOME / "tools", CORE / "originals"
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
    recovery = Recovery(HOME / "recovery", HOME, problems, lambda: threading.Timer(1, os._exit, [ASKED]).start())
    normal = recovery.why is None
    originals = Originals(ORIGINALS, HOME, HOME / ".originals.json", HOME / "replaced")
    if normal:
        for folder in (APPS, TOOLS):
            make_folder(folder, problems)
        for name, wrong in originals.update().items():
            problems.set(f"the original of {name}", wrong)
        path, env = [TOOLS, CORE / "tools"], {}
        apps = Apps(APPS, TOOLS, ORIGINALS / "apps")
    else:       # the originals themselves run, and what they save is kept apart. Nothing in the agent's home is loaded or changed
        path, env = [CORE / "tools", ORIGINALS / "tools"], {"NOVUM_RECOVERY": "user" if recovery.by_user else "repair"}
        apps = Apps(ORIGINALS / "apps", ORIGINALS / "tools", ORIGINALS / "apps", RUN / "recovery" / recovery.id)
    programs = Programs({**os.environ, "PATH": ":".join([*map(str, path), os.environ["PATH"]]), **env})
    runner = Runner(apps, RUN, programs, problems)
    place = HOME if normal else RUN         # in recovery mode the layout and the style are the first ones too
    if not normal:
        (RUN / "layout.json").unlink(missing_ok=True)
    layout = Layout(place / "layout.json", place / "style.css", CORE / "layout.json", apps)
    site = Site(CORE, apps, runner, layout, programs, problems, recovery)

    def look() -> None:
        site.look()
        if normal:
            for name, newer in originals.problems().items():
                problems.set(f"new version of {name}", newer)

    try:
        layout.create()
    except OSError as e:
        problems.set(str(layout.file), str(e))
    page = page_server(4100, site)
    threading.Thread(target=views_server(4109, site).serve_forever, daemon=True).start()
    threading.Thread(target=runner.keep_running, args=(look,), daemon=True).start()
    print("novum is on port 4100" + ("" if normal else ", in recovery mode"), flush=True)
    page.serve_forever()


if __name__ == "__main__":
    main()
