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
        body = {"model": self._name, "stream": False, "tools": tools, "messages": _one_system_message(self._with_pictures(messages))}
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


def _one_system_message(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Many models take a system message only at the top. The later ones go at the end of the message before them, in tags."""
    out = messages[:1]
    notes: list[dict[str, Any]] = []
    for m in messages[1:]:
        (notes if m["role"] == "system" else out).append(m)
        if not out[-1].get("tool_calls"):       # a command may add a message before its own output is there
            _add_notes(out, notes)
            notes = []
    _add_notes(out, notes)
    return out


def _add_notes(messages: list[dict[str, Any]], notes: list[dict[str, Any]]) -> None:
    for note in notes:
        text = f"<system-message>\n{note.get('content') or ''}\n</system-message>"
        if messages[-1]["role"] in ("user", "tool"):
            last = messages.pop()
            new = {**last, "content": f"{last.get('content') or ''}\n\n{text}"}
        else:
            last, new = {}, {"role": "user", "content": text}
        if pictures := [*last.get("images", []), *note.get("images", [])]:
            new["images"] = pictures
        messages.append(new)
