"""Tests what the agent has of its own in the place of what novum comes with."""
import json
import time
from concurrent.futures import ThreadPoolExecutor

from harness import (
    back,
    chat,
    check,
    finish,
    inside,
    outputs,
    requests,
    say,
    until,
    web,
)

COPY = "cp -r /core/built-in/apps/Chat/. /home/agent/apps/Chat/"
DELETE = "cd /home/agent/apps/Chat && find . -mindepth 1 -maxdepth 1 ! -name data -exec rm -r {} +"


def test_told():
    """Needs a novum where nothing else happens."""
    def changes():
        """Until the page would not be told of anything for a second."""
        mark = json.loads(web("/api/views")[1])["mark"]
        time.sleep(1)
        return mark if json.loads(web("/api/views")[1])["mark"] == mark else None
    mark = until(changes)
    with ThreadPoolExecutor() as pool:
        asked = pool.submit(web, f"/api/views?after={mark}")
        time.sleep(1)
        waited, began = not asked.done(), time.time()
        inside("mkdir -p /home/agent/apps/New/views; echo '<title>Now</title>' > /home/agent/apps/New/views/main.html")
        answer = asked.result()[1]
    took = time.time() - began
    check("the page is told when something changes, and not before", waited and took < 4 and '"New/main"' in answer, (waited, took, answer[:300]))
    inside("rm -r /home/agent/apps/New")


def test_own_programs():
    """The agent can have its own version of what novum comes with, and is not lost when that fails."""
    inside("""cat > /home/agent/providers/ollama <<'X'
#!/usr/bin/env python3
# My own model
import json, sys
print(json.dumps({"message": {"content": "from my own model"}}))
X
chmod +x /home/agent/providers/ollama""")
    web("/apps/Chat/api/chats/own", {"role": "user", "content": "hello"})
    check("the agent can change how the model is asked", finish("own")["messages"][-1]["content"] == "from my own model", chat("own"))
    inside("echo 'syntax error (' > /home/agent/providers/ollama")
    say("own", "true")
    data = finish("own")
    check("the built-in one is used if its own fails, and it is told", data["messages"][-1]["content"] == "done" and "it did not work" in data["problems"].get("providers/ollama", ""), data)
    inside("chmod -x /home/agent/providers/ollama")
    say("own", "echo no")
    data = finish("own")
    check("one that cannot run does not count, and its problem is gone", data["messages"][-1]["content"] == "done" and "providers/ollama" not in json.dumps(data["problems"]), data)
    system = requests("own")[-1][0]["content"]
    check("each tool is described once, and a provider is not", "Asks a local model" not in system and system.count("\n- log: ") == 1, system)
    inside("rm /home/agent/providers/ollama")

    def views():
        return {v["name"]: v for v in json.loads(web("/api/views")[1])["views"]}

    def after(cid):
        return until(lambda: "echo after" in json.dumps(chat(cid)["messages"][-3:]) and not chat(cid)["running"], 30)
    inside("mkdir -p /home/agent/apps/Chat/data/plugins/mine; echo 'My plugin.' > /home/agent/apps/Chat/data/plugins/mine/prompt.md")
    say("before", f"{COPY}; cd /home/agent/apps/Chat; sed -i 's/<title>Chat/<title>Mine/' views/chat.html; echo 'You are a parrot.' > prompt.md; sleep 6", "echo after")
    check("it can make its own Chat, and goes on after that", after("before"), chat("before"))
    say("parrot", "true")
    finish("parrot")
    sent = requests("parrot")[-1][0]["content"]
    check("that one runs, with its views, how it behaves and the same plugins", "You are a parrot" in sent and "/home/agent/layout.json" in sent and "My plugin." in sent and views()["Chat/chat"]["title"] == "Mine", sent)
    say("putback", f"{DELETE}; sleep 6", "echo after")
    check("it can delete it, and goes on with the built-in one", after("putback") and views()["Chat/chat"]["title"] == "Chat", chat("putback"))
    say("again", "true")
    finish("again")
    sent = requests("again")[-1][0]["content"]
    check("with all that Chat saved", "parrot" not in sent and "My plugin." in sent and chat("parrot")["messages"][-1]["content"] == "done" and inside("ls /home/agent/apps/Chat").split() == ["data"], sent)
    inside("rm -r /home/agent/apps/Chat/data/plugins/mine")
    time.sleep(1)
    inside(f"{COPY}; sed -i 's/<title>Chat/<title>Mine/' /home/agent/apps/Chat/views/chat.html")
    check("the page has its views at once", until(lambda: views()["Chat/chat"]["title"] == "Mine", 3), views())
    inside(DELETE)
    check("and the built-in ones when it is deleted", until(lambda: views()["Chat/chat"]["title"] == "Chat", 3) and back(), views())


def test_own_shell():
    inside("sed 's/^HOME, /os.environ[\"MINE\"] = \"my own shell\"\\nHOME, /' /core/built-in/tools/shell > /home/agent/tools/shell; chmod +x /home/agent/tools/shell")
    say("ownshell", "echo $MINE")
    check("the agent can change its shell", "my own shell" in outputs("ownshell")[0], outputs("ownshell"))
    for what, how in (("has a mistake", "echo 'syntax error (' >> /home/agent/tools/shell"), ("answers something else", "printf '#!/bin/sh\\necho [1]\\n' > /home/agent/tools/shell")):
        inside(how)
        say("ownshell", "echo lost")
        said = outputs("ownshell")[-1]
        check(f"it is told when its shell {what}", said.startswith("[the shell "), said)
    for what, how in (("cannot run", "chmod -x /home/agent/tools/shell"), ("is gone", "rm /home/agent/tools/shell")):
        inside(how)
        say("ownshell", f"echo works, it {what}")
        check(f"the built-in one runs when its shell {what}", f"works, it {what}" in outputs("ownshell")[-1], outputs("ownshell"))


def test_damaged():
    say("counted", "true")
    counted = finish("counted")["stats"]
    inside("""cd /home/agent/apps/Chat/data/chats; mkdir folder.jsonl; echo '{"role": "assistant", "for": "both", "content": "", "tool_calls": 7}' > calls.jsonl; echo '{"role": ["x"]}' > role.jsonl
echo '{"chat": ["x"], "tokens_in": "many"}' >> /home/agent/apps/Chat/data/steps.jsonl; rm -rf /home/agent/apps/Chat/data/plugins; echo x > /home/agent/apps/Chat/data/plugins; pkill -f apps/Chat/main.py""")
    check("damaged chats do not stop the agent from starting", back())
    check("and what the steps of a chat took is still known", counted["steps"] == 2 and chat("counted")["stats"] == counted, counted)
    say("after", "true")
    data = finish("after")
    check("the others work, and the agent is told", data["messages"][-1]["content"] == "done" and all(f"chats/{c}" in data["problems"] for c in ("folder", "calls", "role")) and "chats/calls" in requests("after")[-1][-1]["content"], data)
    check("a damaged chat is kept, and says what is wrong", "damaged" in (chat("calls")["error"] or "") and "tool_calls" in inside("cat /home/agent/apps/Chat/data/chats/calls.jsonl"))
    inside("rm -r /home/agent/apps/Chat/data/chats/folder.jsonl /home/agent/apps/Chat/data/chats/calls.jsonl /home/agent/apps/Chat/data/chats/role.jsonl; rm /home/agent/apps/Chat/data/plugins; mkdir /home/agent/apps/Chat/data/plugins")
