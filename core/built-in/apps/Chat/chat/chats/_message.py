from typing import Any

SENDERS = ("app", "program", "chat")


def is_for(message: dict[str, Any], who: str) -> bool:
    """If this is for the "user", or the "model"."""
    return message.get("for") in ("both", who)


def attached(message: dict[str, Any]) -> list[dict[str, Any]]:
    """What came with it."""
    return message.get("attached") or []


def sender(message: dict[str, Any]) -> tuple[str, str]:
    """Who sent a system message: if that is an app, a program or a chat, and its name."""
    [(kind, name)] = message["from"].items()
    return kind, name


def is_from_others(message: dict[str, Any]) -> bool:
    """If an app, a program or another chat sent it, and not Chat itself."""
    return message["role"] == "system" and sender(message) != ("app", "Chat")


def mistake(message: dict[str, Any]) -> str | None:
    """What would stop the agent from using a message."""
    calls, came, who = message.get("tool_calls") or [], message.get("attached") or [], message.get("from")
    if message["role"] not in ("user", "assistant", "tool", "system"):
        return f"No message can have the role {str(message['role'])[:50]!r}."
    if message.get("for") not in ("both", "model", "user"):
        return f'Every message needs "for", which is "both", "model" or "user". This is not one of them: {str(message.get("for"))[:50]!r}'
    if message["role"] == "system" and not (isinstance(who, dict) and len(who) == 1 and all(k in SENDERS and isinstance(v, str) for k, v in who.items())):
        return f'Every system message needs "from", such as {{"app": "Garden"}}, {{"program": "backup"}} or {{"chat": "ID"}}. This is not one of them: {str(who)[:50]}'
    for name, value in (("tool_calls", calls), ("attached", came)):
        if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
            return f"{name} must be a list of objects, and this is not: {str(value)[:200]}"
    return None
