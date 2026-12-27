import base64
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PICTURES = 10       # how many of the latest pictures are sent


class RefusedError(Exception):
    """The model will not take these messages."""


class Model:
    def __init__(self, url: str, name: str) -> None:
        self._url, self._name = url, name
        self._known: dict[str, Any] = {}

    def limit(self) -> int:
        """The most tokens it takes. 0 is not known."""
        return int(self._about().get("limit", 0))

    def ask(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
        """Its next message, and what that cost. A picture in a message is a path."""
        body = {"model": self._name, "stream": False, "tools": tools, "messages": _one_system_message(self._with_pictures(_pictures_apart(messages)))}
        attempt = 0
        while True:
            try:
                start = time.time()
                reply = self._post("/api/chat", body, 900)
                return reply["message"], {"time": start, "seconds": round(time.time() - start, 1),
                                          "tokens_in": reply.get("prompt_eval_count", 0), "tokens_out": reply.get("eval_count", 0)}
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")[:1000]
                if e.code not in (429, 500, 502, 503) or attempt == 3:
                    raise RefusedError(f"model returned {e.code}: {detail}") from e
            except OSError:
                if attempt == 3:
                    raise
            time.sleep(5 * 2 ** attempt)
            attempt += 1

    def _post(self, path: str, body: Any, wait: float) -> Any:
        req = urllib.request.Request(self._url + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=wait) as r:
            return json.load(r)

    def _about(self) -> dict[str, Any]:
        if not self._known:
            try:
                info = self._post("/api/show", {"model": self._name}, 10)
                self._known = {"limit": next((v for k, v in info.get("model_info", {}).items() if k.endswith(".context_length")), 0),
                               "sees": "vision" in info.get("capabilities", [])}
            except (OSError, ValueError):
                pass
        return self._known

    def _with_pictures(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Load the latest pictures."""
        left = PICTURES if self._about().get("sees", True) else 0
        out = []
        for m in reversed(messages):
            m = dict(m)
            paths, data = m.pop("images", None) or [], []
            for p in map(str, paths if isinstance(paths, list) else [paths]):
                if left > 0 and p.startswith("/") and Path(p).is_file():
                    data.append(base64.b64encode(Path(p).read_bytes()).decode())
                    left -= 1
                else:
                    m["content"] = f"{m.get('content') or ''}\n[picture not shown: {p}]"
            if data:
                m["images"] = data
            out.append(m)
        return out[::-1]


def _pictures_apart(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Not every model takes a picture in the result of a tool, so it goes in a message of its own."""
    out = []
    for m in messages:
        if m["role"] == "tool" and (paths := m.get("images")):
            names = ", ".join(map(str, paths if isinstance(paths, list) else [paths]))
            out += [{k: v for k, v in m.items() if k != "images"}, {"role": "system", "content": f"What you looked at: {names}", "images": paths}]
        else:
            out.append(m)
    return out


def _one_system_message(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Many models take a system message only at the top. The later ones go at the end of the message before them, in tags.
    One with pictures goes in a user message, where most models take them. Nothing comes between a command and its result."""
    out = messages[:1]
    notes: list[dict[str, Any]] = []
    for m in messages[1:]:
        if m["role"] == "system":
            notes.append(m)
            continue
        if m["role"] != "tool":
            _add_notes(out, notes)
            notes = []
        out.append(m)
    _add_notes(out, notes)
    return out


def _add_notes(messages: list[dict[str, Any]], notes: list[dict[str, Any]]) -> None:
    for note in notes:
        text, last = f"<system-message>\n{note.get('content') or ''}\n</system-message>", messages[-1]
        if last["role"] == "user" or (last["role"] == "tool" and not note.get("images")):
            messages[-1] = last = {**last, "content": f"{last.get('content') or ''}\n\n{text}"}
        else:
            last = {"role": "user", "content": text}
            messages.append(last)
        if note.get("images"):
            last["images"] = [*last.get("images", []), *note["images"]]
