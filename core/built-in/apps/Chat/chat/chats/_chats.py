import itertools
import json
import re
import shutil
import threading
import time
from io import BufferedIOBase
from pathlib import Path
from typing import Any

from chat.files import append_line, read_json, read_lines
from chat.problems import Problems


class DamagedError(Exception):
    """The file of a chat cannot be used. The first line says so to the user."""


class Chats:
    """The files are the truth. No message is kept in memory, because the agent may edit them. A chat is <id>.jsonl, with one message per line, in
    the format in /core/help/providers.md. The role says who wrote it. "user" is only for what the user wrote, and "system" is for what the agent, its
    programs or novum add. "images" is a list of paths, of pictures that the model is shown. "files" is one of all that the user sent with a message. They
    are in a folder for each chat, and are deleted with it. What waits to be read is in <id>.waiting. What is known about the chat itself is in <id>.json, as
    {"provider": "...", "model": "..."} for what answers in it, and "title" if the user gave it a name. "time" is when a message was added, in milliseconds.

    A side chat is <id>_side_<letters>.jsonl. It goes on from another chat and holds only what is its own. Its first line is not a message. It is
    {"from": "<id of the other chat>", "until": <time>}, and what the other chat holds up to that time comes before the rest. "words" there are what the user
    asks about, and "about" is the time of a message in the turn where they are. Without that first line, a side chat is one like any other. A system message
    with "side": "<id of the other chat>" is where the user begins. What is known about the other chat counts for it too.

    A message that the user sends from a side chat to the other one has "from_side": {"id", "asked", "questions", "known", "note"}. note is what the model gets of it."""

    def __init__(self, folder: Path, sent: Path, log: Path, problems: Problems) -> None:
        """sent is the folder for the files that the user sends, and log the file for what each step cost."""
        self._folder, self._sent, self._log, self._problems = folder, sent, log, problems
        self._damaged: set[str] = set()         # the chats with a file that is wrong. It is kept, but left alone
        self._writing = threading.Lock()
        self._last = 0                          # the time of the last message that was added
        self._used: dict[str, int] = {row["chat"]: int(row["tokens_in"] + row["tokens_out"]) for row in self._steps()}

    def _steps(self) -> list[dict[str, Any]]:
        """What each step cost. A line that the agent broke is skipped."""
        numbers = ("tokens_in", "tokens_out", "seconds")
        try:
            rows = read_lines(self._log, "chat")
        except OSError:
            rows = []
        return [row for row in rows if isinstance(row["chat"], str) and all(isinstance(row.get(k), int | float) for k in numbers)]

    def file(self, cid: str) -> Path:
        return self._folder / f"{cid}.jsonl"

    def _waiting_file(self, cid: str) -> Path:
        return self._folder / f"{cid}.waiting"

    def read(self, cid: str) -> list[dict[str, Any]]:
        """All that the agent knows in a chat. In a side chat, that begins with the other one."""
        own, start = self._own(cid), self.start(cid)
        return [*_until(self.read(start["from"]), start["until"]), *own] if start else own

    def start(self, cid: str) -> dict[str, Any]:
        """Where a side chat goes on from. Any other has nothing here."""
        first = next(iter(read_lines(self.file(cid), "from")), {})
        return first if isinstance(first.get("from"), str) and isinstance(first.get("until"), int | float) else {}

    def _own(self, cid: str) -> list[dict[str, Any]]:
        """The messages in the file of a chat."""
        key = f"chats/{cid}"
        try:
            messages = read_lines(self.file(cid), "role")
            wrong = next((w for w in map(_mistake, messages) if w), None)
        except OSError as e:
            messages, wrong = [], str(e)
        if wrong:
            wrong = f"{self.file(cid)} is damaged, so this chat is left alone. Repair the file. {wrong}"
            self._damaged.add(cid)
            self._problems.set(key, wrong)
            raise DamagedError(f"The file of this chat is damaged. Ask for a repair in a new chat.\n{wrong}")
        self._problems.set(key, None)
        return messages

    def append(self, cid: str, message: dict[str, Any]) -> None:
        with self._writing:
            self._last = max(self._last + 1, time.time_ns() // 1_000_000)      # no two have the same
            append_line(self.file(cid), {**message, "time": self._last})

    def go_on(self, source: str, history: list[dict[str, Any]], cid: str, words: str, about: float | None) -> None:
        """Start a side chat that goes on from another one, after history. words are what the user asks about, and about is the time of a message near them."""
        until = max((m["time"] for m in history if _timed(m)), default=0)
        append_line(self.file(cid), {"from": source, "until": until, **({"words": words} if words else {}), **({"about": about} if about else {})})

    def talk(self, cid: str) -> list[dict[str, Any]]:
        """What the user asked in a side chat, each with its answer: {"asked", "files", "answer", "commands"}. An answer is empty until it is there."""
        own, talk = self._own(cid), list[dict[str, Any]]()
        for m in own[max((n for n, m in enumerate(own) if "side" in m), default=-1) + 1:]:
            text = str(m.get("content") or "").strip()
            if m["role"] == "user" and (not talk or talk[-1]["answer"]):
                talk.append({"asked": text, "files": [*(m.get("files") or [])], "answer": "", "commands": []})
            elif m["role"] == "user":       # it was sent while the agent was busy with the one before
                talk[-1]["asked"] += f"\n\n{text}"
                talk[-1]["files"] += m.get("files") or []
            elif m["role"] == "assistant" and talk:
                calls = [c["function"].get("arguments") for c in m.get("tool_calls") or []]
                talk[-1]["commands"] += [c for c in calls if isinstance(c, dict)]
                if not calls:
                    talk[-1]["answer"] = f"{talk[-1]['answer']}\n\n{text}".strip()
        return talk

    def waiting(self, cid: str) -> list[dict[str, Any]]:
        """Messages the agent has not read yet."""
        return read_lines(self._waiting_file(cid), "role")

    def add_waiting(self, cid: str, message: dict[str, Any]) -> None:
        append_line(self._waiting_file(cid), message)

    def take_waiting(self, cid: str) -> None:
        """Move the waiting messages into the chat."""
        for m in self.waiting(cid):
            self.append(cid, m)
        self._waiting_file(cid).unlink(missing_ok=True)

    def ids(self) -> list[str]:
        """Every chat, the latest first."""
        times = {p.stem: p.stat().st_mtime for ext in ("waiting", "jsonl") for p in self._folder.glob(f"*.{ext}")}
        for cid in self._damaged - {*times}:        # it was deleted
            self._damaged.discard(cid)
            self._problems.set(f"chats/{cid}", None)
        return sorted(times, key=times.__getitem__, reverse=True)

    def exists(self, cid: str) -> bool:
        return self.file(cid).exists() or self._waiting_file(cid).exists()

    def main(self, cid: str) -> str:
        """The chat that a side chat belongs to. Any other is its own."""
        return re.sub(r"_side_\w+$", "", cid)

    def sides(self, cid: str) -> list[str]:
        """The side chats of a chat."""
        return [c for c in self.ids() if re.fullmatch(rf"{cid}_side_\w+", c)]

    def delete(self, cid: str) -> None:
        """All of it but what its steps cost."""
        for file in (self.file(cid), self._waiting_file(cid), self._about_file(cid)):
            file.unlink(missing_ok=True)
        shutil.rmtree(self._sent / cid, ignore_errors=True)

    def add_file(self, cid: str, name: str, content: BufferedIOBase, size: int) -> str:
        """Keep a file that the user sends. Gives its path. Another one with that name stays, and this one gets a number."""
        name = re.sub(r"[\x00-\x1f\x7f/\\]", "_", name)[-60:].lstrip(".") or "file"
        folder, start, end = self._sent / cid, Path(name).stem, Path(name).suffix
        folder.mkdir(parents=True, exist_ok=True)
        for number in itertools.count(1):
            file = folder / (name if number == 1 else f"{start}-{number}{end}")
            try:
                out = file.open("xb")
            except FileExistsError:
                continue
            break
        try:
            with out:
                while size and (part := content.read(min(size, 1_000_000))):
                    out.write(part)
                    size -= len(part)
            if size:
                raise OSError(f"{name} was cut off")
        except OSError:
            file.unlink()
            raise
        return str(file)

    def has_file(self, cid: str, path: str) -> bool:
        """If it is one that the user sent in this chat."""
        return Path(path).parent == self._sent / cid and Path(path).is_file()

    def _about_file(self, cid: str) -> Path:
        return self._folder / f"{cid}.json"

    def about(self, cid: str) -> dict[str, Any]:
        """What is known about the chat itself."""
        return read_json(self._about_file(cid))

    def note(self, cid: str, **values: str) -> None:
        """Keep something about the chat itself. An empty text takes it out."""
        with self._writing:
            now = {k: v for k, v in {**self.about(cid), **values}.items() if v}
            self._about_file(cid).write_text(json.dumps(now) + "\n")

    def title(self, cid: str) -> str:
        """The name the user gave it, or how it begins."""
        if name := self.about(cid).get("title"):
            return str(name)
        first = (str(m.get("content") or ", ".join(Path(str(f)).name for f in m.get("files") or [])) for m in self._own(cid) + self.waiting(cid) if m["role"] == "user")
        return next(first, cid)[:60]

    def log_step(self, cid: str, cost: dict[str, Any]) -> None:
        self._used[cid] = cost["tokens_in"] + cost["tokens_out"]
        append_line(self._log, {"chat": cid, **cost})

    def used(self, cid: str) -> int:
        """How many tokens the last step took."""
        return self._used.get(cid, 0)

    def stats(self, cid: str) -> dict[str, float]:
        total: dict[str, float] = {"steps": 0, "tokens_in": 0, "tokens_out": 0, "seconds": 0}
        for row in self._steps():
            if row["chat"] == cid:
                total["steps"] += 1
                for k in ("tokens_in", "tokens_out", "seconds"):
                    total[k] = round(total[k] + row[k], 1)
        return total


def _timed(message: dict[str, Any]) -> bool:
    return isinstance(message.get("time"), int | float)


def _until(messages: list[dict[str, Any]], time: float) -> list[dict[str, Any]]:
    """Those before the first one that was added later. This also works when the agent made the chat shorter, or wrote some of it itself."""
    return messages[:next((n for n, m in enumerate(messages) if _timed(m) and m["time"] > time), len(messages))]


def _mistake(message: dict[str, Any]) -> str | None:
    """What would stop the agent from using a message."""
    calls = message.get("tool_calls") or []
    if message["role"] not in ("user", "assistant", "tool", "system"):
        return f"No message can have the role {str(message['role'])[:50]!r}."
    if not isinstance(calls, list) or not all(isinstance(c, dict) and isinstance(c.get("function"), dict) for c in calls):
        return f"tool_calls must be a list of functions, and this is not: {str(calls)[:200]}"
    return None
