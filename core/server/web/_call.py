import http.client
import select
import socket
import threading
import time
from collections.abc import Callable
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


def call(request: BaseHTTPRequestHandler, file: Path, path: str, more: dict[str, str], answered: Callable[[], None]) -> None:
    """Pass a request on to the socket of an app, and its answer back, as it comes. What is in them is not looked at. If the request asks for
    another protocol, such as a WebSocket, and the app agrees, the connection is theirs from then on.
    more are headers to add to the answer. answered() is called when there is one, which can be long before it ends."""
    app, other, left = _Connection(file), request.headers.get("Upgrade"), threading.Event()
    try:
        body = request.rfile.read(int(request.headers.get("Content-Length") or 0))
        app.putrequest(request.command, path, skip_host=True, skip_accept_encoding=True)
        for k, v in request.headers.items():
            if k.lower() not in OWN:
                app.putheader(k, v)
        app.putheader("Connection", "Upgrade" if other else "close")
        if other:
            app.putheader("Upgrade", other)
        app.endheaders(body or None)
        socket_of_app = app.sock        # app forgets it when the answer says that nothing comes after it
        threading.Thread(target=_hang_up, args=(request.connection, socket_of_app, left), daemon=True).start()
        answer = app.getresponse()
    except (OSError, http.client.HTTPException) as e:
        app.close()
        if left.is_set():       # there is nobody to answer, and nothing is wrong with the app
            return
        raise NoAnswerError(f"{type(e).__name__}: {e}") from e
    answered()
    try:
        agreed = answer.status == http.HTTPStatus.SWITCHING_PROTOCOLS
        if agreed:
            request.protocol_version = "HTTP/1.1"       # a browser wants that for a WebSocket
        request.send_response_only(answer.status, answer.reason)
        if agreed:
            more = {**more, "Connection": "Upgrade", "Upgrade": answer.getheader("Upgrade", "")}
        for k, v in [*((k, v) for k, v in answer.getheaders() if k.lower() not in OWN), *more.items()]:
            request.send_header(k, v)
        request.end_headers()
        if agreed:
            return _join(request, socket_of_app, answer)
        while request.command != "HEAD" and (part := answer.read1(65536)):
            request.wfile.write(part)
    except (OSError, http.client.HTTPException):
        pass        # one of the two is gone
    finally:
        app.close()


def _join(request: BaseHTTPRequestHandler, app: socket.socket, answer: http.client.HTTPResponse) -> None:
    """Pass bytes both ways until one of the two is gone. Some can be in the buffers already, so they are read from those."""
    browser = request.connection
    browser.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)       # do not hold back a key press or a move of the mouse

    def pass_on(read: Callable[[int], bytes], to: socket.socket) -> None:
        try:
            while part := read(65536):
                to.sendall(part)
        except OSError:
            pass
        for end in (browser, app):
            try:
                end.shutdown(socket.SHUT_RDWR)
            except OSError:     # it is closed already
                pass

    back = threading.Thread(target=pass_on, args=(request.rfile.read1, app), daemon=True)
    back.start()
    pass_on(answer.fp.read1, browser)
    back.join()


def _hang_up(browser: socket.socket, app: socket.socket, left: threading.Event) -> None:
    """Tell the app when the browser does not wait for the answer any more. left is set before that."""
    try:
        while app.fileno() >= 0 and browser.fileno() >= 0:
            if select.select([browser], [], [], 0.5)[0]:
                if not browser.recv(1, socket.MSG_PEEK):
                    left.set()
                    app.shutdown(socket.SHUT_RDWR)
                return
    except (OSError, ValueError):
        pass
