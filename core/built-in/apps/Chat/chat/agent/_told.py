from collections.abc import Callable
from pathlib import Path
from typing import Any

from chat.chats import attached, is_for, sender

OURS = ("for", "time", "from", "attached", "event")       # what only Chat and its views use


def told(chat: list[dict[str, Any]], file: Callable[[str], Path]) -> list[dict[str, Any]]:
    """What the model is given of a chat: the messages that are for it, and in words who sent them and what came with them. This is always the same for
    the same chat, so that the model's cache works. file gives the file of a chat."""
    return [given for n, m in enumerate(chat) if is_for(m, "model") for given in _given(m, chat, n, file)]


def _given(m: dict[str, Any], chat: list[dict[str, Any]], n: int, file: Callable[[str], Path]) -> list[dict[str, Any]]:
    message = {k: v for k, v in m.items() if k not in OURS}
    if m["role"] == "assistant":        # the pictures that it showed are in its words
        return [message]
    came = attached(m)
    if pictures := [str(a.get("small") or a["picture"]) for a in came if "picture" in a]:
        message["images"] = pictures
    text, files = str(m.get("content") or ""), [str(a.get("picture") or a["file"]) for a in came if "picture" in a or "file" in a]
    if m["role"] == "user":
        notes = [*(str(a.get("told") or "") for a in came if "chat" in a), *(_quoted(a, chat, n) for a in came if "quote" in a)]
        if files:
            notes.append("\n".join(["The user sent these files with the next message:" if text.strip() or pictures else "The user sent these files:", *files]))
        return [*({"role": "system", "content": note} for note in notes), *([message] if text.strip() or pictures else [])]
    if m["role"] == "system":
        kind, name = sender(m)
        if m.get("event") == "room":
            text = f"This is your summary of what was said and done before, which you do not see any more:\n{text}"
        elif (kind, name) != ("app", "Chat"):
            text = f"The {kind} {name}{f', which is {file(name)},' if kind == 'chat' else ''} sent this:\n{text}"
        message["content"] = "\n".join([text, *(["It came with these files:", *files] if files else [])])
    return [message]


def _quoted(quote: dict[str, Any], chat: list[dict[str, Any]], n: int) -> str:
    """What the model is told when the user quotes words of a chat. It has the time of a message near them, and if they are the agent's."""
    asked = asked_before(chat[:n], quote.get("time"))
    source = f", from your answer{f' to “{asked}”' if asked else ''}" if quote.get("said") else f", from where they asked “{asked}”" if asked else ""
    return f"In the next message, the user quotes this{source}:\n{lines(str(quote['quote']))}"


def asked_before(chat: list[dict[str, Any]], time: float | None) -> str:
    """What the user asked last before the message with that time, in one line. Empty if there is none."""
    asked = ""
    for m in chat:
        if m["role"] == "user" and m.get("content"):
            asked = str(m["content"]).strip().split("\n")[0][:200]
        if m.get("time") == time:
            return asked
    return ""


def lines(words: str) -> str:
    """Words as a quote."""
    return "\n".join(f"> {line}" for line in words.split("\n"))
