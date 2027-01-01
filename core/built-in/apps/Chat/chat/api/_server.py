import contextlib
import hashlib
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
from chat.chats import Chats, DamagedError, mistake, sender
from chat.model import Model
from chat.problems import Problems

MOST = 16           # chats that it remembers what views have of


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, socket: Path, chats: Chats, agent: Agent, model: Model, apps: Sequence[Path], problems: Problems) -> None:
        self.chats, self.agent, self.model, self.apps, self.problems = chats, agent, model, apps, problems
        self._digests: dict[str, tuple[list[dict[str, Any]], list[str]]] = {}
        super().__init__(str(socket), _Api)

    def digests(self, cid: str, messages: list[dict[str, Any]]) -> list[str]:
        """What the first 0, 1, 2 and so on of these messages are in short, so that a view can say which ones it has."""
        before, known = self._digests.pop(cid, ([], [""]))
        same = next((n for n, (a, b) in enumerate(zip(before, messages, strict=False)) if a != b), min(len(before), len(messages)))
        known = known[:same + 1]
        for m in messages[same:]:
            known.append(hashlib.blake2b((known[-1] + json.dumps(m)).encode(), digest_size=8).hexdigest())
        self._digests[cid] = messages, known        # it is the latest one now
        for old in [*self._digests][:-MOST]:
            self._digests.pop(old, None)
        return known


def api_server(socket: Path, chats: Chats, agent: Agent, model: Model, apps: Sequence[Path], problems: Problems) -> socketserver.BaseServer:
    """apps are the folders with apps."""
    return _Server(socket, chats, agent, model, apps, problems)


class _Api(BaseHTTPRequestHandler):
    """README.md has what it can be asked."""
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
        path, _, query = self.path.partition("?")
        chats, model, asked = self.server.chats, self.server.model, {k: v[0] for k, v in parse_qs(query).items()}
        if path == "/chats":
            rows = sorted(map(self._row, chats.ids()), key=lambda row: row["time"], reverse=True)
            if "find" in asked:
                found = chats.find(asked["find"])
                rows = [{"id": r["id"], **found[r["id"]]} for r in rows if r["id"] in found]
            self.send(rows)
        elif chat := re.fullmatch(r"/chats/([\w-]+)", path):
            with contextlib.suppress(OSError):      # the view was closed meanwhile
                self.send(self._chat(chat[1], asked.get("after", "")))
        elif picture := re.fullmatch(r"/chats/([\w-]+)/pictures/([^/]+)", path):
            self._send_picture(chats.picture(picture[1], unquote(picture[2])))
        elif path == "/providers":
            self.send({"picked": self._picked(""), "providers": model.all()})
        elif (provider := re.fullmatch(r"/providers/([^/]+)", path)) and (name := unquote(provider[1])) in model.providers():
            self.send(model.about(name, asked["about"]) if "about" in asked else model.models(name))
        else:
            self.send({"error": "not found"}, code=404)

    def _row(self, cid: str) -> dict[str, Any]:
        head, since = self.server.chats.head(cid), self.server.agent.since(cid)
        return {"id": cid, "title": head.title, "time": since or head.time, "running": since is not None, "background": bool(self.server.agent.behind(cid)), "error": head.problem or self.server.agent.error(cid), "unseen": head.unseen}

    def _picked(self, cid: str) -> dict[str, Any]:
        provider, name = self.server.model.now(cid) or (None, None)
        return {"provider": provider, "model": name, "effort": self.server.model.effort(cid)}

    def _chat(self, cid: str, after: str) -> dict[str, Any]:
        """All about a chat. after is the mark of what the view has, and it gets only the messages that are new since."""
        chats, agent = self.server.chats, self.server.agent
        known = re.fullmatch(r"(\d+)-(\w*)-(\d+)", after)
        if known:
            agent.wait(cid, int(known[3]))
        mark, draft = agent.writing(cid)        # before the messages. What is new after this is in the next answer, and never missed
        try:
            messages, waiting, error, unseen = chats.read(cid), chats.waiting(cid), agent.error(cid), chats.head(cid).unseen
        except (DamagedError, OSError) as e:
            messages, waiting, error, unseen = [], [], str(e), False
        digests = self.server.digests(cid, messages)
        have = int(known[1]) if known else 0
        start = have if known and have < len(digests) and digests[have] == known[2] else 0      # the agent can change what was there before
        return {"mark": f"{len(messages)}-{digests[-1]}-{mark}", "from": start,
                "messages": [{k: v for k, v in m.items() if k != "kept"} for m in messages[start:]],        # not what a provider keeps for itself
                "draft": {k: v for k, v in draft.items() if k != "at"} if draft and draft["at"] == len(messages) else None,
                "waiting": waiting, "running": mark > 0, "background": agent.behind(cid), "error": error, "connect": agent.to_connect(cid),
                "about": {"title": chats.about(cid).get("title") or "", "unseen": unseen, **self._picked(cid)},
                "sides": [side for one in sorted(chats.sides(cid)) for side in self._side(one)],
                "stats": chats.stats(cid), "problems": self.server.problems.now()}

    def _side(self, cid: str) -> list[dict[str, Any]]:
        chats = self.server.chats
        try:
            start, talk, all_ = chats.start(cid), chats.talk(cid), chats.read(cid)
        except (DamagedError, OSError):
            return []
        return [{"id": cid, "running": self.server.agent.running(cid), "words": str(start.get("words") or ""), "about": start.get("about"),
                 "at": max((n for n, m in enumerate(all_) if m.get("event") == "side"), default=0),
                 "talk": [{"asked": t["asked"] or ", ".join(Path(str(f)).name for f in t["files"]), "answer": t["answer"]} for t in talk]}]

    def _send_picture(self, file: Path) -> None:
        kind = mimetypes.guess_type(file.name)[0] or ""
        if not kind.startswith("image/") or not file.is_file():
            return self.send({"error": "not found"}, code=404)
        self.send(file.read_bytes(), kind)

    def do_POST(self) -> None:
        if file := re.fullmatch(r"/chats/([\w-]+)/files/([^/?]+)", self.path):
            return self._keep_file(file[1], unquote(file[2]))
        if self.headers.get("Content-Type") != "application/json":
            return self.send({"error": "bad request"}, code=400)
        try:
            act = self._asked(json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}"))
        except (ValueError, LookupError, TypeError, AttributeError) as e:
            return self.send({"error": f"This makes no sense. {e}"}, code=400)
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
        chats, agent = self.server.chats, self.server.agent
        path = re.fullmatch(r"/chats/([\w-]+)(?:/(about|back|stop|retry|delete))?", self.path)
        if not path:
            raise LookupError(self.path)
        cid, what = path[1], path[2]
        if (what in ("back", "retry") or (what == "about" and "model" not in body)) and not chats.exists(cid):
            raise LookupError(cid)
        match what:
            case "about":
                return self._note(cid, body)
            case "back":
                time = float(body["time"])
                return lambda: agent.take_back(cid, time)
            case "stop":
                return lambda: agent.stop(cid)
            case "retry":
                return lambda: agent.retry(cid)
            case "delete":
                return lambda: agent.delete(cid)
        message, source, about = self._message(cid, body), body.get("side_of"), body.get("about") or {}
        words, near = str(about.get("words") or ""), about.get("time")
        if source is not None and not (isinstance(source, str) and re.fullmatch(r"[\w-]+", source) and chats.exists(source)):
            raise ValueError(f"There is no chat {source}")

        def send() -> None:
            if source:
                agent.branch(source, cid, words, near if isinstance(near, int | float) else None)
            agent.send(cid, message)
        return send

    def _message(self, cid: str, body: dict[str, Any]) -> dict[str, Any]:
        """A message that somebody sends to a chat."""
        chats, role = self.server.chats, body.get("role")
        if role not in ("user", "system"):
            raise ValueError('"role" is "user" if the user wrote this, and "system" with a "from" if anything else did')
        message = {"role": role, **({"from": body.get("from")} if role == "system" else {}), "for": body.get("for", "both"), "content": str(body.get("content") or "")}
        came = body.get("attached") or []
        if wrong := mistake({**message, "attached": came}):
            raise ValueError(wrong)
        if role == "user" and ("from" in body or message["for"] != "both"):
            raise ValueError('A message from the user has no "from", and is for "both"')
        if role == "system":
            kind, name = sender(message)
            if (kind == "app" and not any((apps / name).is_dir() for apps in self.server.apps if "/" not in name)) or (kind == "chat" and not (re.fullmatch(r"[\w-]+", name) and chats.exists(name))):
                raise ValueError(f"There is no {kind} {name}")
        for a in came:
            if not (("quote" in a or a.get("chat") in chats.sides(cid)) if role == "user" and a.keys() & {"quote", "chat"}
                    else a.keys() & {"file", "picture"} and all(isinstance(a[k], str) and chats.has_file(cid, a[k]) for k in ("file", "picture", "small") if k in a)):
                raise ValueError(f"This cannot be attached: {str(a)[:200]}. Send a file first")
        if not message["content"].strip() and not came:
            raise ValueError("It has nothing in it")
        return {**message, **({"attached": came} if came else {})}

    def _note(self, cid: str, body: dict[str, Any]) -> Callable[[], None]:
        """What to change about a chat."""
        chats, model, values = self.server.chats, self.server.model, dict[str, str | bool]()
        if not body or body.keys() - {"title", "unseen", "provider", "model", "effort"}:
            raise ValueError("nothing that can be changed")
        if "title" in body:
            values["title"] = " ".join(str(body["title"]).split())
        if "unseen" in body:
            values["unseen"] = bool(body["unseen"])
        picked = (body["provider"], body["model"], body.get("effort") or "") if body.keys() & {"provider", "model", "effort"} else None
        if picked and not (picked[0] in model.providers() and picked[1] and all(isinstance(p, str) for p in picked)):
            raise ValueError("no such model")

        def note() -> None:
            if picked:
                model.pick(picked[0], picked[1], cid, picked[2])
            if any(values[k] != (chats.about(cid).get(k) or type(values[k])()) for k in values):        # a view says often that it was seen
                chats.note(cid, **values)
        return note

    def address_string(self) -> str:
        return "novum"      # a socket file has no address

    def log_message(self, *args: Any) -> None:
        pass
