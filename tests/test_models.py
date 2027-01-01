"""Tests which model a chat uses, and the providers Ollama and Claude."""
import json

from harness import (
    chat,
    check,
    connecting,
    finish,
    inside,
    requests,
    say,
    secrets,
    until,
    web,
)


def pick(provider, model, cid=None, **effort):
    """For a chat, or in one that is not there yet, and so for new ones."""
    return web(f"/apps/Chat/api/chats/{cid or 'nothing-yet'}/about", {"provider": provider, "model": model, **effort})[0]


def picked_in(cid=None):
    return json.loads(web(f"/apps/Chat/api/chats/{cid}")[1])["about"] if cid else json.loads(web("/apps/Chat/api/providers")[1])["picked"]


def claude(cid):
    """What Claude was sent in this chat."""
    return [r for r in map(json.loads, inside("cat /tmp/claude.jsonl").splitlines()) if f"/chats/{cid}.jsonl" in r["body"]["system"][0]["text"]]


def test_models():
    def models(tool):
        return json.loads(web(f"/apps/Chat/api/providers/{tool}")[1])
    def now(cid=None):
        said = picked_in(cid)
        return said["provider"], said["model"]
    picked = "/home/agent/model.json"
    inside(f"mv {picked} /tmp/model.json")
    web("/apps/Chat/api/chats/none", {"role": "user", "content": "hello"})
    check("without a model, the user is told to pick one", (finish("none")["error"] or "").startswith("There is no model yet.") and now() == now("none") == (None, None), chat("none"))
    check("and picks it in the chat", pick("ollama", "fake", "none") == 200 and now() == now("none") == ("ollama", "fake"), now())
    web("/apps/Chat/api/chats/none/retry", {})
    check("which then goes on", finish("none")["messages"][-1]["content"] == "done", chat("none"))
    known = {p["id"]: (p["name"], p["ready"]) for p in json.loads(web("/apps/Chat/api/providers")[1])["providers"]}
    check("the providers say what they are called and if they are connected", len(known) == 10 and known["ollama"] == ("Ollama", True) and known["xai"] == ("xAI", False), known)
    check("a tool lists its models", models("ollama") == {"models": ["blind", "fake"], "problem": None}, models("ollama"))       # and not those that can use no tools
    check("one that cannot says why", "not connected yet" in models("anthropic")["problem"] and not models("anthropic")["models"], models("anthropic"))
    secrets("add", "--header", "X-Api-Key", "claude", "127.0.0.1:9998", answers="real-key\n")
    inside("mkdir -p /home/agent/apps/Chat/data/plugins/limit; printf '#!/bin/sh\\necho $TOKENS_USED of $TOKENS_LIMIT > /tmp/limit\\n' > /home/agent/apps/Chat/data/plugins/limit/after; chmod +x /home/agent/apps/Chat/data/plugins/limit/after")
    said = connecting("connect", "anthropic")
    check("a provider is given the token of its secret", said == {"problem": None}, said)
    check("only models that work are listed", models("anthropic")["models"] == ["claude-new", "claude-small"], models("anthropic"))
    check("a model that is not there cannot be picked", pick("none", "x") == 400 and pick("ollama", "") == 400 and pick("ollama", 5) == 400)

    say("models", "echo from ollama")
    finish("models")
    check("a pick is saved in the file", pick("anthropic", "claude-new") == 200 and json.loads(inside(f"cat {picked}")) == {"provider": "anthropic", "model": "claude-new"}, inside(f"cat {picked}"))
    check("a chat keeps the model it has when another one is picked for new ones", now("models") == ("ollama", "fake") == now("models_side_1") and now("new") == ("anthropic", "claude-new"), (now("models"), now("new")))
    check("a side question has the model of its chat", pick("anthropic", "claude-new", "models") == 200 and now("models_side_1") == ("anthropic", "claude-new"), now("models"))
    inside("printf '\\211PNG\\r\\n\\032\\nrest' > /tmp/m.png")
    say("models", "echo one", {"look": "/tmp/m.png"}, "echo three")
    data = finish("models")
    sent = [r["body"] for r in claude("models")]
    check("Claude goes on with a chat that another model began", data["messages"][-1]["content"] == "claude is done" and data["messages"][-1]["thinking"] and not data["error"], data["error"] or data["messages"][-1])
    check("it gets its own words back as they were, with the thinking", [b["type"] for b in sent[-1]["messages"][-2]["content"]] == ["thinking", "tool_use"] and json.dumps(sent[-1]).count("signature") == 3, sent[-1])
    check("a picture is in the result", [b["type"] for b in sent[2]["messages"][-1]["content"][0]["content"]] == ["text", "image"], sent[2]["messages"][-1])
    check("the size of the chat is of the model in use", until(lambda: inside("cat /tmp/limit").strip() == "110 of 200000"), inside("cat /tmp/limit"))
    inside("printf '\\211PNG\\r\\n\\032\\n\\0\\0\\0\\015IHDR\\0\\0\\004\\0\\0\\0\\046\\0' > /tmp/long.png; printf '\\377\\330\\377\\340\\0\\004ab\\377\\300\\0\\013\\010\\0\\100\\046\\0more' > /tmp/wide.jpg")     # 1024 x 9728, and 9728 x 64
    say("large", "echo look", {"look": "/tmp/long.png"}, {"look": "/tmp/wide.jpg"})
    finish("large")
    check("a picture with more dots than Claude takes is left out, and the model is told", str(claude("large")[-1]["body"]).count("more than 8000 dots on a side") == 2, chat("large"))
    check("what a tool keeps for itself is in the file, not on the page", "signature" in inside("cat /home/agent/apps/Chat/data/chats/models.jsonl") and "signature" not in json.dumps(data))

    def thinks(cid=None):
        return picked_in(cid)["effort"]
    about = {m: json.loads(web(f"/apps/Chat/api/providers/{m.replace(' ', '?about=')}")[1]) for m in ("anthropic claude-new", "ollama fake", "ollama levels", "ollama blind", "openai gpt-9")}
    check("a provider says how much a model can think", {m: a["efforts"] for m, a in about.items()} == {"anthropic claude-new": ["low", "high"], "ollama fake": ["on", "off"], "ollama levels": ["off", "low", "high"], "ollama blind": [], "openai gpt-9": []}, about)
    check("and how much it reads, and if it sees", [(about[m]["limit"], about[m]["sees"]) for m in ("anthropic claude-new", "ollama fake")] == [(200_000, True), (1000, True)] and about["ollama blind"]["sees"] is False, about)
    check("a model thinks as much as it does by itself until the user picks", thinks("models") == "" and "output_config" not in sent[-1], sent[-1])
    check("what the user picks is for the chat and new ones", pick("anthropic", "claude-new", "models", effort="high") == 200 and thinks("models") == thinks("models_side_1") == thinks() == "high" and json.loads(inside(f"cat {picked}"))["effort"] == "high", inside(f"cat {picked}"))
    say("models", "true")
    finish("models")
    check("and is sent", claude("models")[-1]["body"].get("output_config") == {"effort": "high"}, claude("models")[-1]["body"])
    web("/apps/Chat/api/chats/kept", {"role": "user", "content": "hello"})
    finish("kept")
    check("a new chat keeps it when another model is picked, which begins without it", pick("ollama", "fake") == 200 and thinks("kept") == "high" and thinks() == "", (thinks("kept"), thinks()))
    check("an effort is a text", pick("ollama", "fake", effort=5) == 400)
    pick("ollama", "fake", effort="off")
    web("/apps/Chat/api/chats/quiet", {"role": "user", "content": "hello"})
    finish("quiet")
    check("Ollama is told not to think", json.loads(inside("tail -n 1 /tmp/thinks.jsonl")) is False)
    pick("ollama", "fake", "models")
    say("models", "echo back")
    data, back = finish("models"), requests("models")[-1]
    check("and the other one goes on after Claude", data["messages"][-1]["content"] == "done" and not data["error"] and "anthropic" not in json.dumps(back[1:]) and all(c["function"]["name"] in ("shell", "look") for m in back for c in m.get("tool_calls", [])) and all(m.get("tool_call_id") for m in back if m["role"] == "tool"), data["error"] or back)

    pick("anthropic", "claude-new", "models")
    inside("""sed -i 's/claude is done/shorter/; s/echo three/echo 3/; /"echo one"/{n;d}' /home/agent/apps/Chat/data/chats/models.jsonl
printf '%s\\n' '{"role": "assistant", "for": "both", "content": "an old answer"}' '{"role": "tool", "for": "both", "content": "of nothing"}' '{"role": "assistant", "for": "both", "content": "", "tool_calls": [{"name": "a.b", "arguments": "text"}, {}]}' '{"role": "tool", "for": "both", "content": "first"}' > /home/agent/apps/Chat/data/chats/edited.jsonl""")
    say("models", "true")
    say("edited", "true")
    data, other = finish("models"), finish("edited")
    check("a chat that somebody edited still works", data["messages"][-1]["content"] == other["messages"][-1]["content"] == "claude is done", data["error"] or other["error"])
    text = json.dumps(claude("models")[-1]["body"])
    check("and the edit counts", "shorter" in text and "echo three" not in text and "result is not known" in text, text[-3000:])

    # Chat waits a few seconds before it asks again, so the rest is tested in that time
    pick("anthropic", "claude-new")
    for word in ("CUT", "REFUSE", "BREAK"):
        web(f"/apps/Chat/api/chats/claude{word}", {"role": "user", "content": word})
    def printed(tool, model, said):
        asked = {"messages": [{"role": "system", "content": "read along"}, {"role": "user", "content": said}]}
        *lines, code = inside(f"/core/built-in/providers/{tool} {model} <<< '{json.dumps(asked)}' 2> /tmp/broke; echo $?").splitlines()
        return [json.loads(line) for line in lines], code
    for tool, model, broke, whole in (("ollama", "fake", [{"thinking": "hm"}, {"text": "do"}], [{"thinking": "hm"}, {"text": "do"}, {"text": "ne"}]),
                                      ("anthropic", "claude-new", [{"thinking": "thought 1"}], [{"thinking": "thought 1"}, {"text": "claude is"}, {"text": " done"}])):
        check(f"{tool} ends when the answer breaks, and says that it can work in a moment", printed(tool, model, "BREAK") == (broke, "5"), inside("cat /tmp/broke"))
        (*before, last), code = printed(tool, model, "BREAK")
        said = {k: "".join(p.get(name, "") for p in before) for k, name in (("content", "text"), ("thinking", "thinking"))}
        check(f"{tool} prints pieces of the answer as they come, and ends with the message", before == whole and code == "0" and {k: last["message"][k] for k in said} == said, [before, last])
        check(f"{tool} says what it took", {k: last["usage"][k] for k in ("in", "cached", "out")} == {"in": 100, "cached": 95 if tool == "anthropic" else 80, "out": 10} and 10 in last["usage"]["service"].values(), last)
        (*before, last), code = printed(tool, model, '["echo one"]')
        check(f"{tool} shows a command while the model writes it", [p["calling"] for p in before if "calling" in p] == ["shell"] and json.loads("".join(p.get("arguments", "") for p in before)) == last["message"]["tool_calls"][0]["arguments"] == {"command": "echo one"}, [before, last])

        check(f"{tool} says it when a chat is too long", printed(tool, model, "LONG TOO-BIG") == ([], "6") and inside("cat /tmp/broke").startswith("This chat is too long for this model."), inside("cat /tmp/broke"))

    pick("ollama", "blind")
    say("blind", "printf '\\211PNG\\r\\n\\032\\nrest' > /tmp/q.png", {"look": "/tmp/q.png"})
    finish("blind")
    check("a model that cannot see is told so", "picture not shown, blind cannot see pictures: /home/agent/apps/Chat/data/files/blind/q.png" in requests("blind")[-1][-1]["content"] and "images" not in requests("blind")[-1][-1], requests("blind")[-1][-1])
    asked = [json.loads(line) for line in inside("cat /tmp/tools.jsonl").splitlines()]
    check("and it has no tool to look with, but one that can see does", {tuple(t) for m, t in asked if m == "blind"} == {("shell",)} and {tuple(t) for m, t in asked if m == "fake" and t} == {("shell", "look")}, asked)
    pick("anthropic", "claude-new")
    data = finish("claudeCUT")
    check("an answer that is cut off says so, and runs no half command", "cut off here: max_tokens" in data["messages"][-1]["content"] and not data["messages"][-1].get("tool_calls"), data["messages"][-1])
    check("a refusal is explained", "Claude refuses" in (finish("claudeREFUSE")["error"] or ""), chat("claudeREFUSE"))
    check("an answer that breaks on the way is asked for again", finish("claudeBREAK")["messages"][-1]["content"] == "claude is done", chat("claudeBREAK"))
    wrong = [r["wrong"] for r in map(json.loads, inside("cat /tmp/claude.jsonl").splitlines()) if r["wrong"]]
    check("Claude is never sent what it does not take", not wrong, wrong)

    inside("sed -i s/novum-claude/novum-bad/ /home/agent/providers/anthropic.json")
    web("/apps/Chat/api/chats/badkey", {"role": "user", "content": "hello"})
    check("a wrong key is an error the user sees, and no other model answers", "invalid x-api-key" in (finish("badkey")["error"] or ""), chat("badkey"))
    check("and that they can connect it", chat("badkey")["connect"] and not chat("models")["connect"], chat("badkey"))
    check("the picker says so too", "invalid x-api-key" in models("anthropic")["problem"], models("anthropic"))

    inside("""cat > /home/agent/providers/parrot <<'X'
#!/bin/sh
# A model that says one thing
case $1 in --list) echo polly;; --about) echo '{"limit": 7}';; *) echo "{\\"message\\": {\\"content\\": \\"$1 wants a cracker\\"}}";; esac
X
chmod +x /home/agent/providers/parrot; echo '{"provider": "parrot", "model": "polly"}' > /home/agent/model.json""")
    web("/apps/Chat/api/chats/parrot1", {"role": "user", "content": "hello"})
    check("a tool the agent makes is one program, and is in the picker", finish("parrot1")["messages"][-1]["content"] == "polly wants a cracker" and models("parrot")["models"] == ["polly"], chat("parrot1"))
    inside("printf '#!/bin/sh\\nexit 1\\n' > /home/agent/providers/parrot")
    say("parrot1", "true")
    data = finish("parrot1")
    check("if it fails, no other model answers", (data["error"] or "").startswith("The program parrot does not work.") and data["messages"][-1]["role"] == "user", data)
    inside("rm /home/agent/providers/parrot")
    say("parrot1", "true")
    data = finish("parrot1")
    check("nor when it is gone", (data["error"] or "").startswith("The program parrot is not there any more."), data)
    inside(f"sed -i s/novum-bad/novum-claude/ /home/agent/providers/anthropic.json; mv /tmp/model.json {picked}; rm -r /home/agent/apps/Chat/data/plugins/limit")
