"""Tests the providers that work like OpenAI, as programs: what they print, and what they send to a service that is strict."""
import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from harness import check, inside

FOLDER, NEW = "/core/built-in/providers", ("openai", "xai")
MODELS = {"deepseek": ["deepseek-flash"], "google": ["gemini-9-flash", "gemini-8-flash"], "groq": ["llama-9-instruct"], "mistral": ["m-latest"], "openai": ["gpt-9", "gpt-8"],
          "openrouter": ["a/one", "b/two", "c/draws"], "other": ["local"], "xai": ["grok-9", "grok-8"]}
SHELL = {"type": "function", "function": {"name": "shell", "description": "Runs a command", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}}}}


def run(name, *args, given="", key="key"):
    """What it prints on each line, its exit code, and its errors."""
    out = inside(f"export {name.upper()}_BASE_URL=http://127.0.0.1:9997/{name}/v1 {name.upper()}_API_KEY={key}\n{FOLDER}/{name} {' '.join(args)} 2> /tmp/{name}.err << 'END'\n{given}\nEND\necho \"exit code $?\"; cat /tmp/{name}.err")
    lines, _, rest = out.partition("exit code ")
    code, _, errors = rest.partition("\n")
    return lines.strip().splitlines(), code, errors


def ask(name, messages, model="fake", key="key"):
    lines, code, errors = run(name, model, given=json.dumps({"messages": [{"role": "system", "content": f"chat of {name}"}, *messages], "tools": [SHELL]}), key=key)
    printed = [json.loads(line) for line in lines]
    return printed[:-1] if code == "0" else printed, printed[-1]["message"] if code == "0" else {}, errors


def says(text):
    return {"role": "user", "content": text}


def provider(name):
    listed = run(name, "--list")[0]
    check(f"{name} lists the models that can chat, the newest first", listed == MODELS[name], listed)
    about = json.loads(run(name, "--about", MODELS[name][0])[0][0])
    check(f"{name} says what a model takes", (about["limit"] or name == "other") and (about["sees"] or name in ("groq", "other")), about)

    inside("printf '\\211PNG\\r\\n\\032\\nrest' > /tmp/see.png")
    chat: list[dict[str, Any]] = [says("before"), {"role": "assistant", "content": "I look", "thinking": "of another model", "tool_calls": [{"id": "toolu_1", "function": {"name": "a.b", "arguments": "text"}}, {"function": {}}]},
            {"role": "tool", "tool_call_id": "toolu_1", "content": "first"}, says(json.dumps(["echo one", "echo two"]))]
    pieces, message, errors = ask(name, chat)
    check(f"{name} goes on with a chat of another model", [c["function"] for c in message.get("tool_calls", [])] == [{"name": "shell", "arguments": {"command": "echo one"}}], errors or message)
    chat += [message, {"role": "tool", "tool_call_id": message["tool_calls"][0]["id"], "content": "one", "images": ["/tmp/see.png"]}, {"role": "system", "content": "a note"}]
    _, message, errors = ask(name, chat)
    chat += [message, {"role": "tool", "tool_call_id": message["tool_calls"][0]["id"], "content": "two"}, {"role": "system", "content": "a note"}]
    pieces, message, errors = ask(name, chat)
    check(f"{name} answers", message.get("content") == f"{name} is done" and (message.get("thinking") or name == "google"), errors or message)
    said = {k: "".join(p.get(field, "") for p in pieces) for k, field in (("content", "text"), ("thinking", "thinking"))}
    check(f"{name} prints the answer in pieces as they come", said == {k: message.get(k, "") for k in said} and len(pieces) > 1, [pieces, message])
    sent = json.dumps([r["body"] for r in sent_to(name)][-1])
    check(f"{name} sends the picture, and what the user must know of it", "data:image/png;base64," in sent and "What you looked at: /tmp/see.png" in sent and "the result is not known" in sent, sent)
    back = {"google": "thought_signature", "openrouter": "reasoning_details", "groq": '"reasoning"', "mistral": '"thinking"', "deepseek": "reasoning_content"}.get(name, "encrypted_content" if name in NEW else "")
    check(f"{name} gets back what it wants back", sent.count(back) >= 2 if name != "other" else "reasoning" not in sent, sent)

    chat[5 if name in NEW else 4]["content"] += " edited"
    chat[4]["content"] = "edited"
    check(f"a chat with {name} that somebody edited still works", ask(name, [*chat, message, says("next")])[1].get("content") == f"{name} is done" and "edited" in json.dumps(sent_to(name)[-1]))

    pieces, message, errors = ask(name, [says("BREAK")])
    check(f"{name} is asked again when the answer breaks", {"again": True} in pieces and message.get("content") == f"{name} is done", errors or [pieces, message])
    _, message, errors = ask(name, [says("CUT")])
    check(f"{name} says that an answer was cut off, and runs no half command", "[cut off here: " in message.get("content", "") and not message.get("tool_calls"), errors or message)
    _, message, errors = ask(name, [says("REFUSE")])
    check(f"{name} says it when the model refuses", "refuses" in errors or "content_filter" in message.get("content", ""), errors or message)
    _, message, errors = ask(name, [says("look"), {"role": "assistant", "content": "yes"}, {**says("here"), "images": ["/tmp/see.png"]}], "plain")
    check(f"{name} has a model that takes less, and that works too", message.get("content") == f"{name} is done" and "plain cannot see pictures: /tmp/see.png" in json.dumps(sent_to(name)[-1]), errors)
    wrong = [r["wrong"] for r in sent_to(name) if r["wrong"]]
    check(f"{name} is never sent what it does not take", not wrong, wrong)

    _, _, errors = ask(name, [says("hello")], key="bad")
    check(f"{name} says it when the key is wrong", "does not accept the key" in errors.splitlines()[0] if name != "other" else not errors, errors)
    _, _, errors = ask(name, [says("hello")], key="poor")
    check(f"{name} says it when the money is gone, at once", "no credit left" in errors.splitlines()[0], errors)


def test_providers():
    with ThreadPoolExecutor(len(MODELS)) as pool:
        list(pool.map(provider, MODELS))


def test_efforts():
    """Only a service that says what its models take is asked to think more or less."""
    def about(name, model):
        return json.loads(run(name, "--about", model)[0][0]).get("efforts")
    check("openrouter says how much a model can think", about("openrouter", "a/one") == ["off", "high", "low"] and about("openrouter", "c/draws") == [], about("openrouter", "a/one"))
    check("a model that takes any level, and always thinks, has all but off", about("openrouter", "b/two") == ["minimal", "low", "medium", "high", "xhigh", "max"], about("openrouter", "b/two"))
    check("a service that does not say it has no levels", about("groq", "llama-9-instruct") is None)
    for name, effort, sent in (("openrouter", "low", {"effort": "low"}), ("openrouter", "off", {"effort": "none"}), ("openrouter", "", None), ("groq", "low", None)):
        run(name, "a/one", given=json.dumps({"messages": [says(f"effort {effort}")], "effort": effort}))
        body = next(r["body"] for r in reversed(sent_to(name)) if f"effort {effort}" in json.dumps(r["body"]))
        check(f"{name} is sent the effort {effort or 'that is not there'} as it wants it", body.get("reasoning") == sent, body)


def test_connect():
    """What the setup screen asks a provider."""
    def setup(name, more=""):
        return json.loads(inside(f"{more} {FOLDER}/{name} --setup"))
    for name, host in (("anthropic", "api.anthropic.com"), ("openai", "api.openai.com"), ("google", "generativelanguage.googleapis.com"), ("openrouter", "openrouter.ai")):
        said = setup(name, "env -u ANTHROPIC_BASE_URL -u OPENAI_BASE_URL")
        check(f"{name} says what key it needs, and for where", not said["ready"] and not said["key"]["saved"] and said["key"]["name"] == name and said["key"]["host"] == host and said["key"]["page"].startswith("https://"), said)
    check("a provider with a key is ready", setup("openai", "OPENAI_API_KEY=key")["ready"])
    for name, wrong, right, saved in (("ollama", "http://127.0.0.1:9997", "http://127.0.0.1:9999/", "http://127.0.0.1:9999"), ("other", "http://127.0.0.1:9999", "http://127.0.0.1:9997/other/v1", "http://127.0.0.1:9997/other/v1")):
        def connect(address, name=name):
            return inside(f"env -u OLLAMA_URL {FOLDER}/{name} --connect '{address}'").partition("\n")[0]
        check(f"{name} has an address to set", not setup(name, "env -u OLLAMA_URL")["ready"] and setup(name)["address"]["example"].startswith("http://"))
        check(f"{name} does not take one where nothing is, or something else", "Nothing answers" in connect("http://127.0.0.1:9") and connect(wrong) and "not an address" in connect("here"), connect(wrong))
        check(f"{name} takes one that works, and is ready", not connect(right) and setup(name, "env -u OLLAMA_URL")["ready"] and setup(name, "env -u OLLAMA_URL")["address"]["now"] == saved, inside("cat /home/agent/addresses.json"))
        said = inside(f"{FOLDER}/{name} --setup https://models.example")
        check(f"{name} says which key goes with an address", json.loads(said)["key"]["host"] == "models.example", said)
    inside("rm /home/agent/addresses.json")


def sent_to(name):
    return [r for r in map(json.loads, inside("cat /tmp/copies.jsonl").splitlines()) if r["service"] == name]
