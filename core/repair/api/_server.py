import json
import socketserver
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

from repair.work import Work


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def __init__(self, socket: Path, work: Work) -> None:
        self.work = work
        super().__init__(str(socket), _Api)


def api_server(socket: Path, work: Work) -> socketserver.BaseServer:
    return _Server(socket, work)


class _Api(BaseHTTPRequestHandler):
    """POST /say {"what": ..., "text": ...}     what the user says about something that is being repaired, or the answer that they press
    POST /hide {"what": ...}                 takes the box away, until there is a question"""
    server: _Server

    def do_POST(self) -> None:
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            what, text = str(body["what"]), str(body.get("text") or "").strip()
        except (ValueError, LookupError, TypeError, AttributeError):
            return self._send(400)
        if self.headers.get("Content-Type") != "application/json":      # another website cannot send that
            return self._send(400)
        if self.path == "/hide":
            self.server.work.hide(what)
            return self._send(200)
        self._send(200 if self.path == "/say" and text and self.server.work.say(what, text) else 404)

    def _send(self, code: int) -> None:
        data = json.dumps({"ok": code == 200}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def address_string(self) -> str:
        return "novum"      # a socket file has no address

    def log_message(self, *args: Any) -> None:
        pass
