import contextlib
import itertools
import json
import re
import shutil
import threading
import time
from io import BufferedIOBase
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import unquote

from chat.files import append_line, read_json, read_lines
from chat.problems import Problems

from ._recent import Mark, Recent, mark

# A picture of this computer in what the agent says, as markdown. The view looks for the same, in views/chat/markdown.js
SHOWN = r"""(?i)!\[[^\]]*\]\(\s*<?((?:file://)?[^<>()\n:"]+\.(?:png|jpe?g|gif|webp|svg|avif))>?(?:\s+"[^"]*")?\s*\)"""
COSTS = ("tokens_in", "tokens_cached", "tokens_out", "seconds")


class DamagedError(Exception):
    """The file of a chat cannot be used. The first line says so to the user."""


class Head(NamedTuple):
    """What a list of chats shows of one."""
    title: str              # the name the user gave it, or how it begins
    time: float             # when something was last added, in milliseconds
    unseen: bool            # it finished, and the user has not opened it since
    said: list[tuple[str, float | None]]        # what the user and the agent wrote, each in one line and with its time
    problem: str = ""       # why it cannot be used


class Chats:
    """The files are the truth. What was read from one counts only until it changes, because the agent may edit them. A chat is <id>.jsonl, with one message per line, in
    the format in /core/help/providers.md. The role says who wrote it. "user" is only for what the user wrote, and "system" is for what the agent, its
    programs or novum add.

    Every message also has "for", which says who gets it: "both", "model" or "user". When the model and the user need different things, there is a message
    for each. Such as with files: the user sees them in their own message, which has "files", and the model is told where they are in a system message
    before it.

    "images" is a list of paths, of pictures that the model is shown. "files" is one of all that the user sent with a message. They
    are in a folder for each chat, and are deleted with it. What waits to be read is in <id>.waiting. There, "notes" of a message are what the model is told
    before it. They become messages when the agent reads it. What is known about the chat itself is in <id>.json, as
    {"provider": "...", "model": "..."} for what answers in it, "title" if the user gave it a name, and "unseen" if it finished
    and the user has not opened it since. "time" is when a message was added, in milliseconds.

    A side chat is <id>_side_<letters>.jsonl. It goes on from another chat and holds only what is its own. Its first line is not a message. It is
    {"from": "<id of the other chat>", "until": <time>}, and what the other chat holds up to that time comes before the rest. "words" there are what the user
    asks about, and "about" is the time of a message in the turn where they are. Without that first line, a side chat is one like any other. A system message
    with "side": "<id of the other chat>" is where the user begins. What is known about the other chat counts for it too.

    A system message with "ended": {"pid", "status"} says that a command in the background ended, and one with "stopped" is where the user pressed stop.

    "shows" of the agent's message is {<path>: <copy>}, for the pictures of this computer that are in its text.

    A message that the user sends from a side chat to the other one has "from_side": {"id", "asked", "questions", "known"}. One with words that the user
    quotes has "quote": {"words", "time"}, where time is that of a message near them."""

    def __init__(self, folder: Path, sent: Path, log: Path, home: Path, problems: Problems) -> None:
        """sent is the folder for the files that the user sends, log the file for what each step cost, and home where a path of the agent begins."""
        self._folder, self._sent, self._log, self._home, self._problems = folder, sent, log, home, problems
        self._damaged: set[str] = set()         # the chats with a file that is wrong. It is kept, but left alone
        self._writing = threading.Lock()
        self._last = 0                          # the time of the last message that was added
        self._recent = Recent(16)
        self._heads: dict[str, tuple[list[Mark], Head]] = {}       # how the files of a chat were when it had that head
        self._used: dict[str, int] = {}
        self._stats: dict[str, dict[str, float]] = {}
        with contextlib.suppress(OSError):
            for row in read_lines(log):
                if isinstance(row.get("chat"), str) and all(isinstance(row.get(k), int | float) for k in COSTS):       # the agent may have broken one
                    self._count(row["chat"], row)

    def file(self, cid: str) -> Path:
        return self._folder / f"{cid}.jsonl"

    def _waiting_file(self, cid: str) -> Path:
        return self._folder / f"{cid}.waiting"

    def _files(self, cid: str) -> tuple[Path, ...]:
        return self.file(cid), self._waiting_file(cid), self._about_file(cid)

    def read(self, cid: str) -> list[dict[str, Any]]:
        """All that the agent knows in a chat. In a side chat, that begins with the other one."""
        own, start = self._own(cid), self.start(cid)
        return [*_until(self.read(start["from"]), start["until"]), *own] if start else own

    def start(self, cid: str) -> dict[str, Any]:
        """Where a side chat goes on from. Any other has nothing here."""
        first = next(iter(self._recent.lines(self.file(cid), "from")), {})
        return first if isinstance(first.get("from"), str) and isinstance(first.get("until"), int | float) else {}

    def origin(self, cid: str) -> str:
        """The chat that a side chat goes on from, and that one from, and so on. Any other is its own."""
        while start := self.start(cid):
            cid = start["from"]
        return cid

    def _own(self, cid: str) -> list[dict[str, Any]]:
        """The messages in the file of a chat."""
        key = f"chats/{cid}"
        try:
            messages = self._recent.lines(self.file(cid), "role")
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
        self._add(self.file(cid), message)

    def _add(self, file: Path, message: dict[str, Any]) -> None:
        with self._writing:
            self._last = max(self._last + 1, time.time_ns() // 1_000_000)      # no two have the same
            append_line(file, {**message, "time": self._last})

    def go_on(self, source: str, history: list[dict[str, Any]], cid: str, words: str, about: float | None) -> None:
        """Start a side chat that goes on from another one, after history. words are what the user asks about, and about is the time of a message near them."""
        until = max((m["time"] for m in history if _timed(m)), default=0)
        append_line(self.file(cid), {"from": source, "until": until, **({"words": words} if words else {}), **({"about": about} if about else {})})

    def talk(self, cid: str) -> list[dict[str, Any]]:
        """What the user asked in a side chat, each with its answer: {"asked", "files", "answer", "commands"}. An answer is empty until it is there."""
        own, talk = self._own(cid), list[dict[str, Any]]()
        for m in own[max((n for n, m in enumerate(own) if "side" in m), default=-1) + 1:]:
            if m.get("stopped") and talk and not talk[-1]["answer"]:
                talk[-1]["answer"] = "[stopped by the user]"
            if not is_for(m, "user"):
                continue
            text = str(m.get("content") or "").strip()
            if m["role"] == "user" and (not talk or talk[-1]["answer"]):
                talk.append({"asked": text, "files": [*(m.get("files") or [])], "answer": "", "commands": []})
            elif m["role"] == "user":       # it was sent while the agent was busy with the one before
                talk[-1]["asked"] += f"\n\n{text}"
                talk[-1]["files"] += m.get("files") or []
            elif m["role"] == "assistant" and talk:
                calls = m.get("tool_calls") or []
                talk[-1]["commands"] += [c["arguments"] for c in calls if c.get("name") != "look" and isinstance(c.get("arguments"), dict)]
                if not calls:
                    talk[-1]["answer"] = f"{talk[-1]['answer']}\n\n{text}".strip()
        return talk

    def waiting(self, cid: str) -> list[dict[str, Any]]:
        """Messages the agent has not read yet."""
        return self._recent.lines(self._waiting_file(cid), "role")

    def add_waiting(self, cid: str, message: dict[str, Any]) -> None:
        self._add(self._waiting_file(cid), message)

    def take_back(self, cid: str, time: float) -> None:
        """Remove what the user sent at that time and the agent has not read yet, with its files. An error says that it is not there any more."""
        waiting = self.waiting(cid)
        message = next((m for m in waiting if m["role"] == "user" and m.get("time") == time), None)
        if not message:
            raise FileNotFoundError("The agent has read this already.")
        self._waiting_file(cid).unlink()
        for m in waiting:
            if m is not message:
                append_line(self._waiting_file(cid), m)
        for path in {*(message.get("files") or []), *(message.get("images") or [])}:
            if self.has_file(cid, path):
                Path(path).unlink()

    def take_waiting(self, cid: str) -> None:
        """Move the waiting messages into the chat, each after what the model is told with it."""
        for m in self.waiting(cid):
            for note in m.get("notes") or []:
                self.append(cid, {"role": "system", "content": note, "for": "model"})
            self.append(cid, {k: v for k, v in m.items() if k != "notes"})
        self._waiting_file(cid).unlink(missing_ok=True)

    def ids(self) -> list[str]:
        """Every chat."""
        found = {p.stem for ext in ("waiting", "jsonl") for p in self._folder.glob(f"*.{ext}")}
        for cid in self._damaged - found:        # it was deleted
            self._damaged.discard(cid)
            self._problems.set(f"chats/{cid}", None)
        return sorted(found)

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
        for file in self._files(cid):
            file.unlink(missing_ok=True)
        self._heads.pop(cid, None)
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

    def keep_pictures(self, cid: str, paths: list[str]) -> list[str]:
        """Copies of pictures that the model is shown. A program can write another one to the same path later, and the chat must not change with that."""
        kept = []
        for path in map(str, paths):
            if Path(path).is_file() and not self.has_file(cid, path):       # or else the provider says that it is gone
                with contextlib.suppress(OSError), Path(path).open("rb") as file:
                    path = self.add_file(cid, Path(path).name, file, Path(path).stat().st_size)
            kept.append(path)
        return kept

    def keep_shown(self, cid: str, text: str) -> dict[str, str]:
        """The same for the pictures in what the agent says: {<path as it is in the text>: <copy>}. One that is not there is left out."""
        found = {}
        for path in dict.fromkeys(re.findall(SHOWN, text)):
            file = self._home / unquote(path.removeprefix("file://")).removeprefix("~/")
            with contextlib.suppress(OSError, ValueError):
                if file.is_file():
                    found[path] = self.keep_pictures(cid, [str(file)])[0]
        return found

    def has_file(self, cid: str, path: str) -> bool:
        """If it is one that the user sent in this chat."""
        return Path(path).parent == self._sent / cid and Path(path).is_file()

    def _about_file(self, cid: str) -> Path:
        return self._folder / f"{cid}.json"

    def about(self, cid: str) -> dict[str, Any]:
        """What is known about the chat itself."""
        return read_json(self._about_file(cid))

    def note(self, cid: str, **values: str | bool) -> None:
        """Keep something about the chat itself. An empty text or False takes it out."""
        with self._writing:
            now = {k: v for k, v in {**self.about(cid), **values}.items() if v}
            self._about_file(cid).write_text(json.dumps(now) + "\n")

    def seen(self, cid: str) -> None:
        """The user has it open."""
        if self.about(cid).get("unseen"):
            self.note(cid, unseen=False)

    def head(self, cid: str) -> Head:
        now, known = [mark(f) for f in self._files(cid)], self._heads.get(cid)
        if known and known[0] == now:
            return known[1]
        try:
            head = self._find_head(cid, now)
        except (DamagedError, OSError) as e:
            return Head(f"{cid} (damaged)", _changed(now), False, [], str(e))
        self._heads[cid] = now, head
        return head

    def _find_head(self, cid: str, now: list[Mark]) -> Head:
        about, every = self.about(cid), self._own(cid) + self.waiting(cid)
        messages = [m for m in every if is_for(m, "user")]
        first = next((str(m.get("content") or ", ".join(Path(str(f)).name for f in m.get("files") or [])) for m in messages if m["role"] == "user"), cid)
        time = max((m["time"] for m in every if _timed(m)), default=_changed(now))
        said = [(" ".join(str(m["content"]).split()), m["time"] if _timed(m) else None) for m in messages if m["role"] in ("user", "assistant") and m.get("content")]
        return Head(str(about.get("title") or first[:60]), time, bool(about.get("unseen")), said)

    def find(self, text: str) -> dict[str, dict[str, Any]]:
        """The chats with all these words in one message or in the name, each with the latest such message: a piece of it as "text", its "time", and "in", the
        chat or side chat that has it. What is in a side chat counts for its chat."""
        words, found = text.lower().split(), dict[str, dict[str, Any]]()
        for cid in self.ids() if words else []:
            head, chat = self.head(cid), self.main(cid)
            message, time = next((m for m in reversed(head.said) if all(w in m[0].lower() for w in words)), ("", None))
            if message or (cid == chat and all(w in head.title.lower() for w in words)):
                if not found.get(chat, {}).get("text"):
                    found[chat] = {"text": _piece(message, words[0]), "time": time, "in": cid}
        return found

    def log_step(self, cid: str, cost: dict[str, Any]) -> None:
        self._count(cid, cost)
        append_line(self._log, {"chat": cid, **cost})

    def _count(self, cid: str, cost: dict[str, Any]) -> None:
        self._used[cid] = int(cost["tokens_in"] + cost["tokens_out"])
        total = self.stats(cid)
        self._stats[cid] = {"steps": total["steps"] + 1, **{k: round(total[k] + cost[k], 1) for k in COSTS}}

    def used(self, cid: str) -> int:
        """How many tokens the last step took."""
        return self._used.get(cid, 0)

    def stats(self, cid: str) -> dict[str, float]:
        """What all steps of a chat took together."""
        return self._stats.get(cid) or dict.fromkeys(("steps", *COSTS), 0)


def _changed(files: list[Mark]) -> float:
    """When one of them was last changed, in milliseconds."""
    return max((f[0] for f in files if f), default=0) / 1_000_000


def _piece(message: str, word: str) -> str:
    """A message from a little before a word."""
    at = message.lower().find(word)
    start = message.find(" ", at - 34) + 1 if at > 40 else 0
    return ("… " if start else "") + message[start:start + 200]


def _timed(message: dict[str, Any]) -> bool:
    return isinstance(message.get("time"), int | float)


def _until(messages: list[dict[str, Any]], time: float) -> list[dict[str, Any]]:
    """Those before the first one that was added later. This also works when the agent made the chat shorter, or wrote some of it itself."""
    return messages[:next((n for n, m in enumerate(messages) if _timed(m) and m["time"] > time), len(messages))]


def is_for(message: dict[str, Any], who: str) -> bool:
    """If this is for the "user", or the "model"."""
    return message.get("for") in ("both", who)


def _mistake(message: dict[str, Any]) -> str | None:
    """What would stop the agent from using a message."""
    calls = message.get("tool_calls") or []
    if message["role"] not in ("user", "assistant", "tool", "system"):
        return f"No message can have the role {str(message['role'])[:50]!r}."
    if message.get("for") not in ("both", "model", "user"):
        return f'Every message needs "for", which is "both", "model" or "user". This is not one of them: {str(message.get("for"))[:50]!r}'
    if not isinstance(calls, list) or not all(isinstance(c, dict) for c in calls):
        return f"tool_calls must be a list of objects, and this is not: {str(calls)[:200]}"
    return None
