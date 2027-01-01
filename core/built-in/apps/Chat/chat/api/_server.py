import contextlib
import json
import mimetypes
import re
import socketserver
from collections.abc import Callable, Sequence
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote

from chat.agent import Agent
from chat.chats import Chats, DamagedError
from chat.model import Model
from chat.problems import Problems


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, socket: Path, chats: Chats, agent: Agent, model: Model, apps: Sequence[Path], problems: Problems) -> None:
        self.chats, self.agent, self.model, self.apps, self.problems = chats, agent, model, apps, problems
        super().__init__(str(socket), _Api)


def api_server(socket: Path, chats: Chats, agent: Agent, model: Model, apps: Sequence[Path], problems: Problems) -> socketserver.BaseServer:
    """apps are the folders with apps."""
    return _Server(socket, chats, agent, model, apps, problems)


class _Api(BaseHTTPRequestHandler):
    """GET  /chats                                   [{"id", "title", "time", "running", "background", "error", "unseen"}], the latest first. time is when it began to work, or else when
                                                  something was last added, in milliseconds. background says if it runs commands there. unseen is one that finished and that the user has not opened since
    GET  /chats?find=<words>                      [{"id", "text", "time", "in"}]: the chats in which all these words were said together, the latest first, and what was said
                                                  there. time is of that message, and in is the chat or the side chat that has it. The text is empty if only the name has them
    GET  /chats/<id>                              {"messages", "waiting", "running", "background", "error", "connect", "stats", "problems"}. background has the pids of
                                                  the commands that it runs there, and it goes on when one ends. connect says if the user has to connect the provider
    GET  /chats/<id>/draft?after=<mark>           waits a few seconds for something new in a chat that works, and gives {"running", "mark", "draft"}. draft is
                                                  what the model wrote of its next message so far: {"at": the number of that message, "thinking", "text", "calls", "again"}, or
                                                 null. calls are the commands so far: [{"name", "arguments"}], where arguments is JSON that may stop anywhere.
                                                 again says why the model could not answer, while Chat waits to ask it again
    GET  /chats/<id>/sides                        its side chats, the oldest first: [{"id", "running", "words", "about", "at", "talk": [{"asked", "answer"}]}]. words are
                                                  what the user asked about, about is the "time" of a message near them, and at is how many messages this chat had then
    GET  /chats/<id>/pictures/<message>/<number>  a picture that the model was shown
    GET  /chats/<id>/shows/<message>/<number>     a picture that is in what the agent said, one of the "shows" of that message
    POST /chats/<id> {"text": ...}                a message from the user. A new id starts a chat. With "from", it is a side chat that goes on from that one,
                                                  about {"words", "time"}, which can both be left out. With "side", it tells this chat what came out of that side chat of it.
                                                  With "quote", it is about words of this chat: {"words", "time", "said"}. said is if they are the agent's.
                                                  With "files", the user sent those with it. "images" are the pictures that the model is shown. Both are paths of files sent before
    POST /chats/<id>/files/<name>                 a file that the user sends, as it is and not in JSON. Gives its {"path"}, for the message that comes after it
    POST /chats/<id>/back {"time": ...}           takes back one of the "waiting" messages of the user, by its time. Gives an error if the agent has read it
    POST /chats/<id>/stop {}                      also ends its commands in the background
    POST /chats/<id>/again {}                     goes on after an error. The first line of "error" is for the user, the rest is what exactly went wrong
    POST /chats/<id>/title {"title": ...}         gives the chat a name. An empty one takes it away again
    POST /chats/<id>/seen {}                      the user has it open
    POST /chats/<id>/delete {}                    also deletes its side chats
    GET  /chats/<id>/model                        {"provider", "model", "effort", "providers"}: what answers in this chat, or null, how much it thinks, or empty for as much
                                                  as it does by itself, and all the providers there are
    POST /chats/<id>/model {"provider": ..., "model": ...}       picks another one for this chat and for new ones, from the next step. It can have an "effort"
    GET and POST /model                           the same, only for new ones
    GET  /views/<app>/<view>                      {"there"}: if there is such a view, which an answer can open
    GET  /providers                               [{"id", "name", "ready"}]: what the user calls each provider, and if it is connected. Takes a moment
    GET  /model/<provider>                        {"models", "problem"}: the names of its models, or why it cannot list them
    GET  /model/<provider>?about=<model>          {"limit", "sees", "efforts"}: the most tokens that it takes, or 0 if that is not known, if it sees pictures, or null, and how much
                                                  it can be asked to think, such as ["low", "high"], or empty if it has no levels. Takes a moment"""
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
            words = parse_qs(self.path.partition("?")[2]).get("find")
            rows = sorted(map(self._row, chats.ids()), key=lambda row: row["time"], reverse=True)
            found = chats.find(words[0]) if words else {}
            self.send([{"id": r["id"], **found[r["id"]]} for r in rows if r["id"] in found] if words else rows)
        elif chat := re.fullmatch(r"/chats/([\w-]+)", path):
            self._send_chat(chat[1])
        elif draft := re.fullmatch(r"/chats/([\w-]+)/draft", path):
            after = re.search(r"\bafter=(\d+)", self.path.partition("?")[2])
            with contextlib.suppress(OSError):      # the view was closed meanwhile
                self.send(agent.news(draft[1], int(after[1]) if after else 0))
        elif sides := re.fullmatch(r"/chats/([\w-]+)/sides", path):
            self.send([side for cid in sorted(chats.sides(sides[1])) for side in self._side(cid)])
        elif picture := re.fullmatch(r"/chats/([\w-]+)/(pictures|shows)/(\d+)/(\d+)", path):
            self._send_picture(picture[1], picture[2], int(picture[3]), int(picture[4]))
        elif model := re.fullmatch(r"(?:/chats/([\w-]+))?/model", path):
            provider, name = self.server.model.now(model[1] or "") or (None, None)
            self.send({"provider": provider, "model": name, "effort": self.server.model.effort(model[1] or ""), "providers": self.server.model.providers()})
        elif view := re.fullmatch(r"/views/([^/]+)/([^/]+)", path):
            self.send({"there": any((apps / unquote(view[1]) / "views" / f"{unquote(view[2])}.html").is_file() for apps in self.server.apps)})
        elif path == "/providers":
            self.send(self.server.model.ready())
        elif path.startswith("/model/") and path[7:] in self.server.model.providers():
            of = parse_qs(self.path.partition("?")[2]).get("about")
            self.send(self.server.model.about(path[7:], of[0]) if of else self.server.model.models(path[7:]))
        else:
            self.send({"error": "not found"}, code=404)

    def _row(self, cid: str) -> dict[str, Any]:
        head, since = self.server.chats.head(cid), self.server.agent.since(cid)
        return {"id": cid, "title": head.title, "time": since or head.time, "running": since is not None, "background": bool(self.server.agent.behind(cid)), "error": head.problem or self.server.agent.error(cid), "unseen": head.unseen}

    def _side(self, cid: str) -> list[dict[str, Any]]:
        chats = self.server.chats
        try:
            start, talk, all_ = chats.start(cid), chats.talk(cid), chats.read(cid)
        except (DamagedError, OSError):
            return []
        return [{"id": cid, "running": self.server.agent.running(cid), "words": str(start.get("words") or ""), "about": start.get("about"),
                 "at": max((n for n, m in enumerate(all_) if "side" in m), default=0),
                 "talk": [{"asked": t["asked"] or ", ".join(Path(str(f)).name for f in t["files"]), "answer": t["answer"]} for t in talk]}]

    def _send_chat(self, cid: str) -> None:
        chats, agent = self.server.chats, self.server.agent
        try:
            messages, waiting, error = chats.read(cid), chats.waiting(cid), agent.error(cid)
        except (DamagedError, OSError) as e:
            messages, waiting, error = [], [], str(e)
        messages = [{k: v for k, v in m.items() if k != "kept"} for m in messages]      # not what a provider keeps for itself
        self.send({"messages": messages, "waiting": waiting, "running": agent.running(cid), "background": agent.behind(cid), "error": error, "connect": agent.to_connect(cid), "stats": chats.stats(cid), "problems": self.server.problems.now()})

    def _send_picture(self, cid: str, kind: str, message: int, number: int) -> None:
        try:    # only pictures that a chat mentions
            said = self.server.chats.read(cid)[message]
            file = Path([*(said["images"] if kind == "pictures" else said["shows"].values())][number])
            data = file.read_bytes()
        except (LookupError, TypeError, AttributeError, OSError, DamagedError):
            return self.send({"error": "not found"}, code=404)
        self.send(data, mimetypes.guess_type(file.name)[0] or "application/octet-stream")

    def do_POST(self) -> None:
        if file := re.fullmatch(r"/chats/([\w-]+)/files/([^/?]+)", self.path):
            return self._keep_file(file[1], unquote(file[2]))
        if self.headers.get("Content-Type") != "application/json":
            return self.send({"error": "bad request"}, code=400)
        try:
            act = self._asked(json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}"))
        except (ValueError, LookupError, TypeError, AttributeError):
            return self.send({"error": "bad request"}, code=400)
        try:
            act()
        except (DamagedError, OSError) as e:
            return self.send({"error": str(e)}, code=500)
        self.send({"ok": True})

    def _keep_file(self, cid: str, name: str) -> None:
        if self.headers.get("Content-Type") != "application/octet-stream":      # another website cannot send that
            return self.send({"error": "bad request"}, code=400)
        try:
            path = self.server.chats.add_file(cid, name, self.rfile, int(self.headers.get("Content-Length") or 0))
        except OSError as e:
            return self.send({"error": str(e)}, code=500)
        self.send({"path": path})

    def _asked(self, body: Any) -> Callable[[], None]:
        """What to do. An error says that it makes no sense."""
        chats, agent, model = self.server.chats, self.server.agent, self.server.model
        path = re.fullmatch(r"/chats/([\w-]+)(?:/(back|stop|again|title|model|seen|delete))?|/(model)", self.path)
        if not path:
            raise LookupError(self.path)
        cid, what = path[1] or "", path[2] or path[3]
        if cid and what in ("back", "again", "title", "model", "seen") and not chats.exists(cid):
            raise LookupError(cid)
        match what:
            case "model":
                provider, name, effort = body["provider"], body["model"], body.get("effort") or ""
                if provider not in model.providers() or not isinstance(name, str) or not name or not isinstance(effort, str):
                    raise ValueError("no such model")
                return lambda: model.pick(provider, name, cid, effort)
            case "back":
                time = float(body["time"])
                return lambda: agent.take_back(cid, time)
            case "stop":
                return lambda: agent.stop(cid)
            case "again":
                return lambda: agent.again(cid)
            case "seen":
                return lambda: chats.seen(cid)
            case "delete":
                return lambda: agent.delete(cid)
            case "title":
                title = " ".join(str(body["title"]).split())
                return lambda: chats.note(cid, title=title)
        text, files, images = str(body["text"]), body.get("files") or [], body.get("images") or []
        if not all(isinstance(f, str) and chats.has_file(cid, f) for f in [*files, *images]):
            raise LookupError("no such file")
        source, about, side = body.get("from"), body.get("about") or {}, body.get("side")
        if side and side not in chats.sides(cid):
            raise LookupError("no such side chat")
        words, near = str(about.get("words") or ""), about.get("time")
        quote = body.get("quote") or {}
        when = quote.get("time")
        quoted = (str(quote["words"]), when if isinstance(when, int | float) else None, bool(quote.get("said"))) if quote else None

        def say() -> None:
            if isinstance(source, str) and re.fullmatch(r"[\w-]+", source):
                agent.branch(source, cid, words, near if isinstance(near, int | float) else None)
            agent.say(cid, text, files, images, side, quoted)
        return say

    def address_string(self) -> str:
        return "novum"      # a socket file has no address

    def log_message(self, *args: Any) -> None:
        pass
