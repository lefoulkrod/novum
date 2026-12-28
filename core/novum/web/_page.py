import json
import mimetypes
import re
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from novum.agent import Agent
from novum.chats import Chats
from novum.programs import Programs
from novum.views import Layout, Views


@dataclass
class Site:
    """What the servers show and control."""
    folder: Path        # has index.html, novum.js and novum.css
    chats: Chats
    agent: Agent
    views: Views
    layout: Layout
    programs: Programs


class Server(ThreadingHTTPServer):
    def __init__(self, port: int, handler: type[BaseHTTPRequestHandler], site: Site) -> None:
        self.site = site
        super().__init__(("0.0.0.0", port), handler)


def page_server(port: int, site: Site) -> ThreadingHTTPServer:
    return Server(port, Page, site)


class Page(BaseHTTPRequestHandler):
    """The page, the core's own views, and /api."""
    server: Server

    @property
    def site(self) -> Site:
        return self.server.site

    def views_folder(self) -> Path:
        return self.site.views.own

    def send(self, body: Any, kind: str = "application/json", code: int = 200) -> None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def send_file(self, base: Path, name: str) -> None:
        path = (base / name).resolve()
        if not path.is_relative_to(base.resolve()) or not path.is_file():
            return self.send({"error": "not found"}, code=404)
        self.send(path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream")

    def is_json(self) -> bool:
        """Requiring JSON stops other websites from posting here through the user's browser."""
        return self.headers.get("Content-Type") == "application/json"

    def body(self) -> bytes:
        return self.rfile.read(int(self.headers.get("Content-Length", 0)))

    def do_GET(self) -> None:
        path, site = unquote(self.path.partition("?")[0]), self.site
        if path == "/":
            self.send((site.folder / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif path in ("/novum.js", "/novum.css"):
            self.send_file(site.folder, path[1:])
        elif path == "/style.css":
            self.send_file(site.layout.style.parent, site.layout.style.name)
        elif path == "/api/views":
            place, version, wrong = site.layout.read()
            style = str(site.layout.style.stat().st_mtime_ns) if site.layout.style.is_file() else None
            self.send({"views": site.views.list(), "layout": place, "version": version, "problem": wrong, "style": style})
        elif path == "/api/chats":
            self.send([{"id": c, "title": site.chats.title(c), "running": site.agent.running(c)} for c in site.chats.ids()])
        elif chat := re.fullmatch(r"/api/chats/([\w-]+)", path):
            self.send_chat(chat[1])
        elif picture := re.fullmatch(r"/api/chats/([\w-]+)/pictures/(\d+)/(\d+)", path):
            self.send_picture(picture[1], int(picture[2]), int(picture[3]))
        elif path.strip("/").split("/")[0] != "api":
            self.send_view(path)
        else:
            self.send({"error": "not found"}, code=404)

    def send_chat(self, cid: str) -> None:
        chats, agent = self.site.chats, self.site.agent
        self.send({"messages": chats.read(cid), "waiting": chats.waiting(cid), "running": agent.running(cid),
                   "error": agent.error(cid), "stats": chats.stats(cid), "problems": agent.problems()})

    def send_picture(self, cid: str, message: int, number: int) -> None:
        try:    # only pictures that a chat mentions
            file = Path(self.site.chats.read(cid)[message]["images"][number])
        except (LookupError, TypeError):
            file = Path("/")
        self.send_file(file.parent, file.name)

    def send_view(self, path: str) -> None:
        view = re.fullmatch(r"/([^./][^/]*)/(.*)", path, re.S)
        if view:
            self.send_file(self.views_folder() / view[1], view[2] or "index.html")
        else:
            self.send({"error": "not found"}, code=404)

    def do_POST(self) -> None:
        chat = re.fullmatch(r"/api/chats/([\w-]+)(/stop)?", self.path)
        place = re.fullmatch(r"/api/layout(/reset|/undo)?", self.path)
        if not (chat or place) or not self.is_json():
            return self.send({"error": "bad request"}, code=400)
        body = json.loads(self.body() or b"{}")
        if place:
            return self.change_layout(place[1], body)
        if chat and chat[2]:
            self.site.agent.stop(chat[1])
        elif chat:
            source = body.get("from")       # the chat that a side chat starts as a copy of
            self.site.agent.say(chat[1], str(body["text"]), source if isinstance(source, str) and re.fullmatch(r"[\w-]+", source) else None)
        self.send({"ok": True})

    def change_layout(self, how: str | None, body: dict[str, Any]) -> None:
        layout = self.site.layout
        if how == "/reset":
            version: str | None = layout.reset()
        elif how == "/undo":
            version = layout.undo_reset()
        else:
            version = layout.save(body.get("layout"), body.get("version"))
        self.send({"version": version}, code=200 if version else 409)

    def log_message(self, *args: Any) -> None:
        pass
