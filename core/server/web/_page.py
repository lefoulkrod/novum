import contextlib
import hashlib
import json
import mimetypes
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import parse_qs, unquote

from server.apps import App

from ._call import NoAnswerError, call
from ._site import Site

HOLD = 20           # seconds that the page waits for a change, before it is told that there is none


class Server(ThreadingHTTPServer):
    def __init__(self, port: int, handler: type[BaseHTTPRequestHandler], site: Site) -> None:
        self.site = site
        super().__init__(("0.0.0.0", port), handler)


def page_server(port: int, site: Site) -> ThreadingHTTPServer:
    return Server(port, Page, site)


class Page(BaseHTTPRequestHandler):
    """The page, the built-in views in recovery mode, /api for the page itself, and /apps/<app>/api for the apps."""
    server: Server
    # Whatever an app answers here is never a part of the page, also if a browser opens it by itself.
    call_headers: ClassVar[dict[str, str]] = {"Content-Security-Policy": "sandbox"}

    @property
    def site(self) -> Site:
        return self.server.site

    def may_show(self) -> bool:
        """Only what the agent cannot have changed. A page of the agent's on this address could change the page around it."""
        return self.site.apps.locked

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

    def app(self) -> tuple[App | None, str]:
        """The app that the address is in, and the rest of it."""
        m = re.fullmatch(r"/apps/([^./][^/]*)/(.*)", unquote(self.path.partition("?")[0]), re.S)
        return (self.site.apps.all().get(m[1]), m[2]) if m else (None, "")

    def was_call(self) -> bool:
        """Answers a call to the API of an app, if this is one."""
        m = re.fullmatch(r"/apps/([^/]+)/api(/.*)", self.path, re.S)
        if not m:
            return False
        name, origin = unquote(m[1]), self.headers.get("Origin")
        app = self.site.apps.all().get(name)
        if origin and origin.partition("//")[2] != self.headers.get("Host"):        # another website
            self.send({"error": "not from here"}, code=403)
        elif not app or not (app.folder / "start").is_file():
            self.send({"error": f"there is no app {name} with a program called start"}, code=404)
        elif self.site.installs.done(app) is None and not self.site.runner.socket(name).exists():      # one that runs already still answers
            self.send({"error": f"what {name} needs is being installed"}, code=503)
        else:
            try:
                call(self, self.site.runner.socket(name), m[2], self.call_headers, lambda: self.site.problems.set(f"apps/{name}/api", None))
            except NoAnswerError as e:
                self.site.problems.set(f"apps/{name}/api", f"it does not answer. {e}")
                self.send({"error": f"{name} does not answer"}, code=502)
        return True

    def do_GET(self) -> None:
        path, site = unquote(self.path.partition("?")[0]), self.site
        if self.was_call():
            return
        if path == "/":
            self.send((site.folder / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif path in ("/novum.js", "/novum.css"):
            self.send_file(site.folder, path[1:])
        elif path.startswith("/windows/"):
            self.send_file(site.folder / "windows", path.removeprefix("/windows/"))
        elif path == "/style.css":
            self.send_file(site.layout.style.parent, site.layout.style.name)
        elif path == "/look.css" and (look := site.looks.picked()[1]):
            self.send_file(look.parent, look.name)
        elif path == "/api/looks":
            self.send(site.looks.all())
        elif path == "/api/views":
            self.send_now(self.asked("after"))
        elif path == "/api/providers":
            self.send(site.providers.all())
        elif provider := re.fullmatch(r"/api/providers/([^/]+)(/models)?", path):
            self.send(site.providers.models(provider[1]) if provider[2] else site.providers.one(provider[1], self.asked("address")))
        else:
            app, name = self.app()
            if app and self.may_show():
                in_data = name.startswith("data/")
                self.send_file(app.data if in_data else app.folder, name.removeprefix("data/") if in_data else name)
            else:
                self.send({"error": "not found"}, code=404)

    def asked(self, name: str) -> str:
        """What the address says after the question mark."""
        return parse_qs(self.path.partition("?")[2]).get(name, [""])[0]

    def send_now(self, after: str) -> None:
        """All that the page shows, and a mark of it. A page that has it already gives that mark as after, and is answered when something is different."""
        watch, end, pause = self.site.watch, time.monotonic() + HOLD, 0.05
        while True:
            count, now = watch.count(), self.site.now()
            mark = hashlib.sha256(json.dumps(now).encode()).hexdigest()[:16]
            left = end - time.monotonic()
            if mark != after or left <= 0:
                with contextlib.suppress(OSError):      # the page was closed meanwhile
                    self.send({**now, "mark": mark})
                return
            watch.wait(count, left)
            time.sleep(pause)       # what changes together is told together. Longer each time, because a program can write all the time what the page does not show
            pause = min(2 * pause, 0.5)

    def do_POST(self) -> None:
        if self.was_call():
            return
        if not re.fullmatch(r"/api/(layout(/reset|/undo)?|scheme|look|problems|log|recovery|providers/[^/]+/(connect|test))", self.path) or not self.is_json():
            return self.send({"error": "bad request"}, code=400)
        try:
            body = json.loads(self.body() or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return self.send({"error": "this is not JSON"}, code=400)
        if self.path == "/api/problems":
            wrong = body.get("problem")
            self.site.report(str(body.get("view")), str(wrong)[:500] if wrong else None)
        elif self.path == "/api/log":
            return self.log(body)
        elif self.path == "/api/scheme":
            scheme = body.get("scheme")
            if scheme not in ("light", "dark", None):
                return self.send({"error": "scheme must be light, dark or null"}, code=400)
            if not self.site.layout.set_scheme(scheme):
                return self.send({"error": "the style cannot be changed"}, code=409)
        elif self.path == "/api/look":
            if not self.site.looks.pick(str(body.get("look"))):
                return self.send({"error": "there is no such look"}, code=404)
        elif self.path == "/api/recovery":
            return self.send({"restarts": self.site.recovery.enter() if body.get("on") else self.site.recovery.leave()})
        elif provider := re.fullmatch(r"/api/providers/([^/]+)/(connect|test)", unquote(self.path)):
            providers = self.site.providers
            return self.send({"problem": providers.connect(provider[1], str(body.get("address"))) if provider[2] == "connect" else providers.test(provider[1], str(body.get("model")))})
        else:
            return self.change_layout(self.path.removeprefix("/api/layout"), body)
        self.send({"ok": True})

    def log(self, body: dict[str, Any]) -> None:
        """What the command log asks: {"app", "text", "problem": true or false}, or {"fixed": id}."""
        if "fixed" in body:
            found = self.site.problems.fix(body["fixed"])
            return self.send({"ok": True} if found else {"error": f"There is no open problem {body['fixed']}."}, code=200 if found else 404)
        app, text = body.get("app"), str(body.get("text"))
        if app not in self.site.apps.all():
            app = None
        if body.get("problem"):
            return self.send({"id": self.site.problems.report(app, text)})
        self.site.logs.write(app, text)
        self.send({"ok": True})

    def other(self) -> None:
        """Any other method is only for apps."""
        if not self.was_call():
            self.send({"error": "bad request"}, code=400)

    do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = other

    def change_layout(self, how: str, body: dict[str, Any]) -> None:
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
