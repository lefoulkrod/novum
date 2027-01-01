from pathlib import Path
from typing import Any

from chat.chats import Chats, is_for

LONGEST = 12_000        # letters of what was said in a side chat, that the other chat is told. The last answer is always whole
COMMANDS = 30
SIDE = """This is a side chat, and its file is {own}. It goes on from {file}, with all that was said there until now.{about}

The user asks one thing here, in the next message. Answer only that, and keep it short. The other chat goes on with its own work, so do not carry on with it here. \
The user can send it what comes out of this."""


def side_note(chats: Chats, cid: str) -> str:
    """What the agent is told where a side chat begins."""
    return SIDE.format(own=chats.file(cid), file=chats.file(chats.start(cid)["from"]), about=_about(chats, cid))


def from_side(chats: Chats, cid: str, side: str, text: str) -> tuple[dict[str, Any], str]:
    """What a message of the user says about one of the side chats of a chat, and what the model is told. Only what is new, if it was told of that before."""
    talk = chats.talk(side)
    known = max((int(m["from_side"].get("known") or 0) for m in [*chats.read(cid), *chats.waiting(cid)] if isinstance(m.get("from_side"), dict) and m["from_side"].get("id") == side), default=0)
    new = talk[known:] or talk[-1:]
    said = [f"User: {_asked(t)}\nYou: {t['answer'] or '[no answer yet]'}" for t in new]
    keep = len(said)
    while keep > 1 and sum(map(len, said[-keep:])) > LONGEST:
        keep -= 1
    left = len(said) - keep
    done = [_command(c) for t in new for c in t["commands"]]
    parts = [
        f"The user went on with a side chat that you were told of before, up to question {known}, and sends you what came out of it since." if known
        else "The user had a side chat with you about something in this chat, and sends you what came out of it.",
        _about(chats, side).strip(),
        "What was said there:" + (f"\n[the first {left} of these {len(said)} questions are left out here, and are in the file]" if left else ""),
        *said[left:],
        "What you did there, so files can be different from what you know:\n" + "\n".join([*([f"- [{len(done) - COMMANDS} more before these]"] if len(done) > COMMANDS else []), *done[-COMMANDS:]])
        if done else "You ran no commands there.",
        f"All of it is in {chats.file(side)}. Read that if you need the details.",
        "What the user says about it is the next message." if text.strip()
        else "The user wrote nothing with it, and expects a reply. If something was decided there that is not done yet, do it now. If not, say in a sentence what you take from it.",
    ]
    return {"id": side, "asked": next((t["asked"] or ", ".join(Path(str(f)).name for f in t["files"]) for t in new), ""), "questions": len(new),
            "known": len([t for t in talk if t["answer"]])}, "\n\n".join(p for p in parts if p)


def _about(chats: Chats, side: str) -> str:
    """The words that the user asked about, and where they are from."""
    start = chats.start(side)
    if not (words := str(start.get("words") or "")):
        return ""
    asked = _asked_before(chats, start["from"], start.get("about"))
    return f"\n\nIt is about these words{f', from your answer to “{asked}”' if asked else ''}:\n{_lines(words)}"


def quote_note(chats: Chats, cid: str, words: str, time: float | None, said: bool) -> str:
    """What the model is told when the user quotes words of a chat. time is that of a message near them, and said is if they are the agent's."""
    asked = _asked_before(chats, cid, time)
    source = f", from your answer{f' to “{asked}”' if asked else ''}" if said else f", from where they asked “{asked}”" if asked else ""
    return f"In the next message, the user quotes this{source}:\n{_lines(words)}"


def _asked_before(chats: Chats, cid: str, time: float | None) -> str:
    """What the user asked last before the message with that time, in one line. Empty if there is none."""
    asked = ""
    for m in chats.read(cid):
        if m["role"] == "user" and is_for(m, "user") and m.get("content"):
            asked = str(m["content"]).strip().split("\n")[0][:200]
        if m.get("time") == time:
            return asked
    return ""


def _lines(words: str) -> str:
    return "\n".join(f"> {line}" for line in words.split("\n"))


def _asked(talk: dict[str, Any]) -> str:
    return "\n".join(filter(None, [talk["asked"], f"[with these files: {', '.join(map(str, talk['files']))}]" if talk["files"] else ""]))


def _command(arguments: dict[str, Any]) -> str:
    """One line, with what it was for if the agent said that."""
    command, why = str(arguments.get("command") or "").strip().split("\n")[0][:200], arguments.get("why")
    return f"- {why.strip()}: {command}" if isinstance(why, str) and why.strip() else f"- {command}"
