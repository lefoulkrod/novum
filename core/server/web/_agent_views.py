import json
import os
import re
import select
import socket
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import IO, Any, ClassVar

from server.apps import App
from server.files import make_folder, write_json

from ._page import Page, Server
from ._site import Site


def views_server(port: int, site: Site) -> ThreadingHTTPServer:
    return Server(port, AgentViews, site)


class AgentViews(Page):
    """The views, on a port of their own. The agent can change them. To a browser that is another website, so they cannot touch the page.
    They can use the same APIs."""
    call_headers: ClassVar = {}

    def do_GET(self) -> None:
        if self.path.partition("?")[0] == "/":
            return self.send({"error": "not found"}, code=404)
        super().do_GET()

    def send_view(self) -> None:
        app, name = self.app()
        if not app:
            return self.send({"error": "not found"}, code=404)
        in_data = name.startswith("data/")
        self.send_file(app.data if in_data else app.folder, name.removeprefix("data/") if in_data else name)

    def do_POST(self) -> None:
        """Save a data file: /apps/<app>/data/<name>.json. Or run a program: /apps/<app>/<program>, with a list of arguments."""
        app, name = self.app()
        if not app or re.match(r"/apps/[^/]+/api/", self.path):
            return super().do_POST()
        if not name or not self.is_json():
            return self.send({"error": "bad request"}, code=400)
        try:
            value = json.loads(self.body())
        except ValueError:
            return self.send({"error": "this is not JSON"}, code=400)
        if name.endswith(".json"):
            file = re.fullmatch(r"data/([\w-][\w.-]*)", name)
            if not file:
                return self.send({"error": "bad request"}, code=400)
            make_folder(app.data)
            write_json(app.data / file[1], value)
            return self.send({"ok": True})
        program = self.site.apps.program(app, name)
        if not program:
            return self.send({"error": f"there is no program {name} in the app's folder or in your tools, or it is not executable"}, code=404)
        if not isinstance(value, list) or not all(isinstance(a, str) and "\0" not in a for a in value):
            return self.send({"error": "the arguments must be a list of texts"}, code=400)
        self.run(program, value, app)

    def run(self, program: Path, args: list[str], app: App) -> None:
        """Answer with a line of JSON for each line the program prints, {"out": text} or {"err": text}, and at the end {"code": number}."""
        writing = threading.Lock()

        def tell(message: dict[str, Any]) -> None:
            try:
                with writing:
                    self.wfile.write(json.dumps(message).encode() + b"\n")
            except OSError:     # the view is gone, which is noticed below
                pass

        def pass_on(pipe: IO[bytes], kind: str) -> None:
            with pipe:
                for line in pipe:
                    tell({kind: line.decode(errors="replace")})

        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        (out, to_out), (err, to_err) = _pipe(), _pipe()
        readers = [threading.Thread(target=pass_on, args=a, daemon=True) for a in ((out, "out"), (err, "err"))]
        try:
            with to_out, to_err:        # the program has its own then, and they end when it does
                proc = self.site.programs.start([program, *args], app.folder, to_out, to_err, PYTHONUNBUFFERED="1", NOVUM_APP=app.name, NOVUM_DATA=str(app.data))
        except OSError as e:
            out.close()
            err.close()
            tell({"err": f"{e}\n"})
            return tell({"code": 126})
        for r in readers:
            r.start()
        while proc.poll() is None:
            # The view was closed or loaded again, or it called stop.
            if select.select([self.connection], [], [], 0.05)[0] and not self.connection.recv(1, socket.MSG_PEEK):
                self.site.programs.kill(proc)
                proc.wait()
        for r in readers:
            r.join(1)       # not for ever, because something it left running can hold on to the output
        tell({"code": proc.returncode})


def _pipe() -> tuple[IO[bytes], IO[bytes]]:
    """Where to read, and where to write."""
    read, write = os.pipe()
    return open(read, "rb"), open(write, "wb")
