import json
import mimetypes
import re
import socketserver
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

from chat.agent import Agent
from chat.chats import Chats, DamagedError


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, socket: Path, chats: Chats, agent: Agent) -> None:
        self.chats, self.agent = chats, agent
        super().__init__(str(socket), _Api)


def api_server(socket: Path, chats: Chats, agent: Agent) -> socketserver.BaseServer:
    return _Server(socket, chats, agent)


class _Api(BaseHTTPRequestHandler):
    """GET  /chats                                   [{"id", "title", "running"}], the latest first
    GET  /chats/<id>                              {"messages", "waiting", "running", "error", "stats", "problems"}
    GET  /chats/<id>/pictures/<message>/<number>  a picture that the chat mentions
    POST /chats/<id> {"text": ...}                a message from the user. A new id starts a chat. With "from", it starts as a copy of that one
    POST /chats/<id>/stop {}"""
    server: _Server

    def send(self, body: Any, kind: str = "application/json", code: int = 200) -> None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        path, chats, agent = self.path.partition("?")[0], self.server.chats, self.server.agent
        if path == "/chats":
            self.send([{"id": c, "title": self._title(c), "running": agent.running(c)} for c in chats.ids()])
        elif chat := re.fullmatch(r"/chats/([\w-]+)", path):
            self._send_chat(chat[1])
        elif picture := re.fullmatch(r"/chats/([\w-]+)/pictures/(\d+)/(\d+)", path):
            self._send_picture(picture[1], int(picture[2]), int(picture[3]))
        else:
            self.send({"error": "not found"}, code=404)

    def _title(self, cid: str) -> str:
        try:
            return self.server.chats.title(cid)
        except (DamagedError, OSError):
            return f"{cid} (damaged)"

    def _send_chat(self, cid: str) -> None:
        chats, agent = self.server.chats, self.server.agent
        try:
            messages, waiting, error = chats.read(cid), chats.waiting(cid), agent.error(cid)
        except (DamagedError, OSError) as e:
            messages, waiting, error = [], [], str(e)
        self.send({"messages": messages, "waiting": waiting, "running": agent.running(cid), "error": error, "stats": chats.stats(cid), "problems": agent.problems()})

    def _send_picture(self, cid: str, message: int, number: int) -> None:
        try:    # only pictures that a chat mentions
            file = Path(self.server.chats.read(cid)[message]["images"][number])
            data = file.read_bytes()
        except (LookupError, TypeError, OSError, DamagedError):
            return self.send({"error": "not found"}, code=404)
        self.send(data, mimetypes.guess_type(file.name)[0] or "application/octet-stream")

    def do_POST(self) -> None:
        chat = re.fullmatch(r"/chats/([\w-]+)(/stop)?", self.path)
        if not chat or self.headers.get("Content-Type") != "application/json":
            return self.send({"error": "bad request"}, code=400)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            text = None if chat[2] else str(body["text"])
        except (ValueError, LookupError, TypeError):
            return self.send({"error": "bad request"}, code=400)
        try:
            if text is None:
                self.server.agent.stop(chat[1])
            else:
                source = body.get("from")       # the chat that a side chat starts as a copy of
                self.server.agent.say(chat[1], text, source if isinstance(source, str) and re.fullmatch(r"[\w-]+", source) else None)
        except (DamagedError, OSError) as e:
            return self.send({"error": str(e)}, code=500)
        self.send({"ok": True})

    def address_string(self) -> str:
        return "novum"      # a socket file has no address

    def log_message(self, *args: Any) -> None:
        pass
