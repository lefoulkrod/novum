"""Tests the providers that work like OpenAI, as programs: what they print, and what they send to a service that is strict."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from harness import check, connecting, inside, secrets

FOLDER, NEW = "/core/built-in/providers", ("openai", "xai")
MODELS = {"deepseek": ["deepseek-flash"], "google": ["gemini-9-flash", "gemini-8-flash"], "groq": ["llama-9-instruct"], "mistral": ["m-latest"], "openai": ["gpt-9", "gpt-8"],
          "openrouter": ["a/one", "b/two", "c/draws"], "other": ["local"], "xai": ["grok-9", "grok-8"]}
SHELL = {"name": "shell", "description": "Runs a command", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}}}


def run(name, *args, given="", key="key"):
    """What it prints on each line, its exit code, and its errors."""
    config = json.dumps({"address": f"http://127.0.0.1:9997/{name}/v1", "token": key})
    out = inside(f"echo '{config}' > /home/agent/providers/{name}.json\n{FOLDER}/{name} {' '.join(args)} 2> /tmp/{name}.err << 'END'\n{given}\nEND\necho \"exit code $?\"; cat /tmp/{name}.err")
    lines, _, rest = out.partition("exit code ")
    code, _, errors = rest.partition("\n")
    return lines.strip().splitlines(), code, errors


def printed_by(name, messages, model="fake", key="key"):
    lines, code, errors = run(name, model, given=json.dumps({"messages": [{"role": "system", "content": f"chat of {name}"}, *messages], "tools": [SHELL]}), key=key)
    return [json.loads(line) for line in lines], code, errors


def ask(name, messages, model="fake", key="key"):
    printed, code, errors = printed_by(name, messages, model, key)
    return printed[:-1] if code == "0" else printed, printed[-1]["message"] if code == "0" else {}, errors


def says(text):
    return {"role": "user", "content": text}


def provider(name):
    listed = run(name, "--list")[0]
    check(f"{name} lists the models that can chat, the newest first", listed == MODELS[name], listed)
    about = json.loads(run(name, "--about", MODELS[name][0])[0][0])
    check(f"{name} says what a model takes", (about["limit"] or name == "other") and (about["sees"] or name in ("groq", "other")), about)

    chat: list[dict[str, Any]] = [says("before"), {"role": "assistant", "content": "I look", "thinking": "of another model", "tool_calls": [{"id": "toolu_1", "name": "a.b", "arguments": "text"}, {}]},
            {"role": "tool", "tool_call_id": "toolu_1", "content": "first"}, says(json.dumps(["echo one", "echo two"]))]
    pieces, message, errors = ask(name, chat)
    check(f"{name} goes on with a chat of another model", [{k: c[k] for k in ("name", "arguments")} for c in message.get("tool_calls", [])] == [{"name": "shell", "arguments": {"command": "echo one"}}], errors or message)
    chat += [message, {"role": "tool", "tool_call_id": message["tool_calls"][0]["id"], "content": "one", "images": ["/tmp/see.png"]}, {"role": "system", "content": "a note"}]
    pieces, message, errors = ask(name, chat)
    check(f"{name} shows a command while the model writes it", [p["calling"] for p in pieces if "calling" in p] == ["shell"] and json.loads("".join(p.get("arguments", "") for p in pieces)) == {"command": "echo two"}, pieces)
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

    printed, code, errors = printed_by(name, [says("BREAK")])
    check(f"{name} ends when the answer breaks, and says that it can work in a moment", code == "5" and errors and not any("message" in p for p in printed), (printed, code, errors))
    printed, code, errors = printed_by(name, [says("CUT")])
    check(f"{name} says that an answer was cut off, and leaves out half a command", code == "0" and printed[-1]["cut"] in ("length", "max_output_tokens") and not printed[-1]["message"].get("tool_calls"), errors or printed)
    usage = printed[-1]["usage"]
    check(f"{name} says what the answer took, also in the words of the service", {k: v for k, v in usage.items() if k != "service"} == {"in": 100, "cached": 80, "out": 10} and 100 in usage["service"].values(), usage)
    printed, code, errors = printed_by(name, [says("REFUSE")])
    check(f"{name} says it when the model refuses", (code == "3" and "refuses" in errors) or printed[-1].get("cut") == "content_filter", errors or printed)
    _, code, errors = printed_by(name, [says("LONG")])
    check(f"{name} says it when a chat is too long", code == "6" and errors.startswith("This chat is too long for fake."), (code, errors))
    _, message, errors = ask(name, [says("look"), {"role": "assistant", "content": "yes"}, {**says("here"), "images": ["/tmp/see.png"]}], "plain")
    check(f"{name} has a model that takes less, and that works too", message.get("content") == f"{name} is done" and "plain cannot see pictures: /tmp/see.png" in json.dumps(sent_to(name)[-1]), errors)
    wrong = [r["wrong"] for r in sent_to(name) if r["wrong"]]
    check(f"{name} is never sent what it does not take", not wrong, wrong)

    _, _, errors = ask(name, [says("hello")], key="bad")
    check(f"{name} says it when the key is wrong", "does not accept the key" in errors.splitlines()[0] if name != "other" else not errors, errors)
    _, code, errors = printed_by(name, [says("hello")], key="poor")
    check(f"{name} says it when the money is gone, which does not go away", code == "1" and "no credit left" in errors.splitlines()[0], (code, errors))


def test_providers():
    inside("printf '\\211PNG\\r\\n\\032\\nrest' > /tmp/see.png")
    with ThreadPoolExecutor(len(MODELS)) as pool:
        list(pool.map(provider, MODELS))


def test_remembered():
    """What a service read once, it finds unchanged at the next step, also when a note that was at the end is gone."""
    def call(n):
        return [{"role": "assistant", "content": "", "tool_calls": [{"id": f"call{n:05}", "name": "shell", "arguments": {"command": f"echo {n}"}}]}, {"role": "tool", "tool_call_id": f"call{n:05}", "content": f"{n}"}]
    def plain(said):
        """Without the marks that say what to remember."""
        return json.loads(re.sub(r', "cache_control": {"type": "ephemeral"}', "", json.dumps(said)))
    start, note = [says("remember"), *call(1)], {"role": "system", "content": "a note that is gone the next time"}
    for name, model, key in (("openai", "fake", "prompt_cache_key"), ("xai", "fake", "prompt_cache_key"), ("mistral", "fake", "prompt_cache_key"), ("openrouter", "anthropic/fake", "session_id")):
        for messages in ([*start, note], [*start, *call(2)]):
            _, message, errors = ask(name, messages, model)
            check(f"{name} answers when there is something to remember", message, errors)
        first, second = (r["body"] for r in sent_to(name)[-2:])
        check(f"{name} is told which chat it is", first[key] == second[key] and 16 < len(first[key]) < 65, (first, second))
        before, after = (r.get("input") or r["messages"] for r in (first, second))
        if name in ("openai", "openrouter"):
            check(f"{name} finds all but the note as it was", len(before) > 3 and "a note" in json.dumps(before[-1]) and plain(before[:-1]) == plain(after[:len(before) - 1]), (before, after))
        if name == "openrouter":
            check("Claude at openrouter is told to remember all but the note", ["cache_control" in json.dumps(m) for m in before] == [True, False, False, True, False], before)


def test_efforts():
    """Only a service that says what its models take is asked to think more or less."""
    def about(name, model):
        return json.loads(run(name, "--about", model)[0][0]).get("efforts")
    check("openrouter says how much a model can think", about("openrouter", "a/one") == ["off", "high", "low"] and about("openrouter", "c/draws") == [], about("openrouter", "a/one"))
    check("a model that takes any level, and always thinks, has all but off", about("openrouter", "b/two") == ["minimal", "low", "medium", "high", "xhigh", "max"], about("openrouter", "b/two"))
    check("a service that does not say it has no levels", about("groq", "llama-9-instruct") is None)
    for name, effort, sent in (("openrouter", "low", {"effort": "low"}), ("openrouter", "off", {"effort": "none"}), ("openrouter", "", None)):
        run(name, "a/one", given=json.dumps({"messages": [says(f"effort {effort}")], "effort": effort}))
        body = next(r["body"] for r in reversed(sent_to(name)) if f"effort {effort}" in json.dumps(r["body"]))
        check(f"{name} is sent the effort {effort or 'that is not there'} as it wants it", body.get("reasoning") == sent, body)
    for name, model, more in (("groq", "llama-9-instruct", ""), ("ollama", "fake", ""), ("anthropic", "claude-new", "max")):
        said = inside(f"""{FOLDER}/{name} {model} <<< '{{"messages": [{{"role": "user", "content": "hi"}}], "effort": "{more or "low"}"}}' 2>&1; echo $?""").splitlines()
        check(f"{name} says it when a model does not know an effort", said[-1] == "3" and len(said) > 1, said)


def test_connect():
    """What a provider says it needs, how it is given that, and what Model providers does with both."""
    def setup(name):
        return json.loads(inside(f"{FOLDER}/{name} --setup"))
    def connect(name, **config):
        """The first line of what is wrong, and the exit code."""
        said = inside(f"echo '{json.dumps(config)}' | {FOLDER}/{name} --connect 2>&1; echo $?").splitlines()
        return said[0] if len(said) > 1 else "", said[-1]
    def file(name):
        return json.loads(inside(f"cat /home/agent/providers/{name}.json"))
    inside("mkdir /tmp/kept; mv /home/agent/providers/*.json /tmp/kept")
    for name, host in (("anthropic", "api.anthropic.com"), ("openai", "api.openai.com"), ("google", "generativelanguage.googleapis.com"), ("openrouter", "openrouter.ai")):
        said = setup(name)
        check(f"{name} says which secret it needs, and for where", not said["ready"] and said["secret"]["host"] == host and said["secret"]["page"].startswith("https://"), said)
    for name in ("anthropic", "openai", "ollama", "other"):
        said = inside(f"""{FOLDER}/{name} some-model <<< '{{"messages": [{{"role": "user", "content": "hi"}}]}}' 2>&1; echo $?""").splitlines()
        check(f"{name} says that it is not connected, with an exit code of its own", "is not connected yet" in said[0] and said[-1] == "4", said)
    place = "http://127.0.0.1:9997/openai/v1"
    refused = connect("openai", address=place, token="bad")
    check("a token that is refused is not kept", "does not accept the key" in refused[0] and refused[1] == "4" and not setup("openai")["ready"], refused)
    check("one that works is", connect("openai", address=place, token="key") == ("", "0") and setup("openai")["ready"] and file("openai") == {"address": place, "token": "key"}, file("openai"))
    check("what is not given stays, and null takes one away", connect("openai", token="new") == ("", "0") and file("openai") == {"address": place, "token": "new"} and connect("openai", token=None)[1] == "4", file("openai"))

    for name, away, wrong, right in (("ollama", "does not answer", "http://127.0.0.1:9997", "http://127.0.0.1:9999/"), ("other", "Nothing answers", "http://127.0.0.1:9999", "http://127.0.0.1:9997/other/v1")):
        check(f"{name} has an address to set", not setup(name)["ready"] and not setup(name)["address"]["now"] and "http://" in str(setup(name)["address"]))
        check(f"{name} does not take one where nothing is, or something else", away in connect(name, address="http://127.0.0.1:9")[0]
              and connect(name, address=wrong)[0] and "not an address" in connect(name, address="here")[0], connect(name, address=wrong))
        check(f"{name} takes one that works, and is ready", connect(name, address=right) == ("", "0") and setup(name)["ready"] and setup(name)["address"]["now"] == right.rstrip("/"), setup(name))

    def listed(name):
        return next(p for p in connecting("list")["providers"] if p["id"] == name)
    own = "127.0.0.1:9997"
    check("Model providers shows what is connected, and what a new secret is for", listed("other")["ready"] and not listed("groq")["ready"] and listed("groq")["secret"]["name"] == "groq" and not listed("groq")["secret"]["saved"], listed("groq"))
    said = secrets("add", "mine", own, answers="real-key\n")
    fake = next(line.strip() for line in said.splitlines() if line.strip().startswith("novum-"))
    inside(f"""echo '{{"address": "http://{own}/groq/v1"}}' > /home/agent/providers/groq.json""")
    check("it finds the secret, whatever its name is", listed("groq")["secret"]["name"] == "mine" and connecting("secret", own, "Authorization") == {"name": "mine"}, listed("groq"))
    check("and gives its fake token to the provider", connecting("connect", "groq") == {"problem": None} and file("groq")["token"] == fake and listed("groq")["ready"], file("groq"))
    check("an address gets the token that is for it, and no other", connecting("connect", "ollama", "http://127.0.0.1:9999") == {"problem": None} and "token" not in file("ollama")
          and connecting("connect", "other", f"http://{own}/other/v1") == {"problem": None} and file("other")["token"] == fake, (file("ollama"), file("other")))
    connecting("connect", "openai")
    picked = connecting("pick", "openai", "gpt-8")
    check("a model that does not answer is not picked", "no credit left" in picked["problem"] and "gpt-8" not in inside("cat /home/agent/model.json"), picked)
    inside("mv /tmp/kept/*.json /home/agent/providers/; rmdir /tmp/kept")


def sent_to(name):
    return [r for r in map(json.loads, inside("cat /tmp/copies.jsonl").splitlines()) if r["service"] == name]
