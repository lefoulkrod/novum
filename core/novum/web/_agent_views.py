import json
import re
import select
import socket
import subprocess
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import IO, Any
from urllib.parse import unquote

from novum.files import write_json

from ._page import Page, Server, Site


def views_server(port: int, site: Site) -> ThreadingHTTPServer:
    return Server(port, AgentViews, site)


class AgentViews(Page):
    """The agent's views, on a port of their own. To a browser that is another website, so they cannot touch the page
    or the core's own views. They can use the same /api."""

    def views_folder(self) -> Path:
        return self.site.views.folder

    def do_GET(self) -> None:
        if self.path.partition("?")[0] == "/":
            return self.send({"error": "not found"}, code=404)
        super().do_GET()

    def do_POST(self) -> None:
        """Save a data file: /<view>/<name>.json. Or run a program: /<view>/<program>, with a list of arguments."""
        if self.path.startswith("/api/"):
            return super().do_POST()
        m = re.fullmatch(r"/([^./][^/]*)/(.+)", unquote(self.path), re.S)
        if not m or not (self.views_folder() / m[1]).is_dir() or not self.is_json():
            return self.send({"error": "bad request"}, code=400)
        folder, name = self.views_folder() / m[1], m[2]
        try:
            value = json.loads(self.body())
        except ValueError:
            return self.send({"error": "this is not JSON"}, code=400)
        if name.endswith(".json"):
            if not re.fullmatch(r"[\w-][\w.-]*", name):
                return self.send({"error": "bad request"}, code=400)
            write_json(folder / name, value)
            return self.send({"ok": True})
        file = self.site.views.program(m[1], name)
        if not file:
            return self.send({"error": f"there is no program {name} in the view's folder or in your tools, or it is not executable"}, code=404)
        if not isinstance(value, list) or not all(isinstance(a, str) and "\0" not in a for a in value):
            return self.send({"error": "the arguments must be a list of texts"}, code=400)
        self.run(file, value, folder)

    def run(self, file: Path, args: list[str], folder: Path) -> None:
        """Answer with a line of JSON for each line the program prints, {"out": text} or {"err": text}, and at the end {"code": number}."""
        writing = threading.Lock()

        def tell(message: dict[str, Any]) -> None:
            try:
                with writing:
                    self.wfile.write(json.dumps(message).encode() + b"\n")
            except OSError:     # the view is gone, which is noticed below
                pass

        def pass_on(pipe: IO[bytes] | None, kind: str) -> None:
            for line in pipe or ():
                tell({kind: line.decode(errors="replace")})

        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            proc = self.site.programs.start([file, *args], folder, subprocess.PIPE, subprocess.PIPE, PYTHONUNBUFFERED="1")
        except OSError as e:
            tell({"err": f"{e}\n"})
            return tell({"code": 126})
        readers = [threading.Thread(target=pass_on, args=a, daemon=True) for a in ((proc.stdout, "out"), (proc.stderr, "err"))]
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
