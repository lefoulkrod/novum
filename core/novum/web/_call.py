import http.client
import select
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

START = 10          # seconds an app gets to open its socket
OWN = ("connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "proxy-authenticate", "proxy-authorization")     # headers for one connection only


class NoAnswerError(Exception):
    """The app did not answer. Nothing was sent to the browser yet."""


class _Connection(http.client.HTTPConnection):
    def __init__(self, file: Path) -> None:
        super().__init__("localhost")
        self._file = file

    def connect(self) -> None:
        end = time.monotonic() + START
        while True:
            self.sock = socket.socket(socket.AF_UNIX)
            try:
                return self.sock.connect(str(self._file))
            except (FileNotFoundError, ConnectionRefusedError):     # it is still starting
                self.sock.close()
                if time.monotonic() > end:
                    raise
                time.sleep(0.05)


def call(request: BaseHTTPRequestHandler, file: Path, path: str, more: dict[str, str]) -> None:
    """Pass a request on to the socket of an app, and its answer back, as it comes. What is in them is not looked at.
    more are headers to add to the answer."""
    app = _Connection(file)
    try:
        body = request.rfile.read(int(request.headers.get("Content-Length") or 0))
        app.putrequest(request.command, path, skip_host=True, skip_accept_encoding=True)
        for k, v in request.headers.items():
            if k.lower() not in OWN:
                app.putheader(k, v)
        app.putheader("Connection", "close")
        app.endheaders(body or None)
        threading.Thread(target=_hang_up, args=(request.connection, app.sock), daemon=True).start()
        answer = app.getresponse()
    except (OSError, http.client.HTTPException) as e:
        app.close()
        raise NoAnswerError(f"{type(e).__name__}: {e}") from e
    try:
        request.send_response_only(answer.status, answer.reason)
        for k, v in [*((k, v) for k, v in answer.getheaders() if k.lower() not in OWN), *more.items()]:
            request.send_header(k, v)
        request.end_headers()
        while request.command != "HEAD" and (part := answer.read1(65536)):
            request.wfile.write(part)
    except (OSError, http.client.HTTPException):
        pass        # one of the two is gone
    finally:
        app.close()


def _hang_up(browser: socket.socket, app: socket.socket) -> None:
    """Tell the app when the browser does not wait for the answer any more."""
    try:
        while app.fileno() >= 0 and browser.fileno() >= 0:
            if select.select([browser], [], [], 0.5)[0]:
                if not browser.recv(1, socket.MSG_PEEK):
                    app.shutdown(socket.SHUT_RDWR)
                return
    except (OSError, ValueError):
        pass
