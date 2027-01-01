"""Tests the container: the user that the agent is, and how it stops and starts again."""
import json
import time

from harness import (
    VIEWS,
    back,
    chat,
    check,
    finish,
    inside,
    log,
    outputs,
    problems,
    run_program,
    say,
    until,
    web,
)


def test_user():
    """The agent is an ordinary user with sudo. It cannot stop or change novum by accident."""
    page = json.loads(web("/api/views")[1])
    web("/api/layout", {"layout": page["layout"], "version": page["version"]})
    inside("""mkdir -p /home/agent/apps/Root/views; cd /home/agent/apps/Root; echo hi > views/main.html; printf '#!/bin/sh\\nid -un; echo oops >> /dev/stderr; [ -w $NOVUM_DATA ] && echo can save\\n' > who; cp who start
printf '#!/bin/sh\\nid -un; sudo sh -c "id -un; echo hi > /etc/installed; echo \\\\$HOME"\\n' > install; chmod +x who start install""")
    check("the programs of an app run as the user agent", until(lambda: log("Root") == "[starting]\nagent\noops\ncan save\n"), log("Root"))
    check("an install does too, and can use sudo", (inside("cat /etc/installed"), log("Root-install")) == ("hi\n", "[starting]\nagent\nroot\n/root\n[exit code 0]\n"), log("Root-install"))
    web("/apps/Root/data/saved.json", {"a": 1}, port=VIEWS)
    lines = run_program("/apps/Root/who", [])[1]
    check("so does what a view runs", {"out": "agent\n"} in lines and {"err": "oops\n"} in lines and {"out": "can save\n"} in lines, lines)
    say("user", "id -un; echo $HOME; sudo id -un", "head -c 1 /run/novum/problems.json /run/novum/logs/novum.log; echo x > /run/novum/problems.json; rm -f /run/novum/problems.json; echo x >> /run/novum/logs/novum.log")
    o = outputs("user")
    check("so do the commands of the agent, with sudo when it wants", o[0].startswith("agent\n/home/agent\nroot\n"), o[0])
    check("it can read the problems and the log, and not change them", o[1].count("==>") == 2 and o[1].count("Permission denied") == 3 and "exit code 0" not in o[1] and isinstance(problems(), dict), o[1])
    others = inside("find /home/agent ! -user agent")
    check("all that novum writes in its home is the agent's", not others, others)


def test_pkill():
    core = inside("pgrep -f core/server/main.py")
    say("killer", "pkill python", "echo after")
    data = until(lambda: (now := chat("killer"))["messages"][-1]["content"] == "done" and now, 40) or chat("killer")
    check("after pkill python in the shell the chat goes on", "after" in json.dumps(data["messages"][-2]), data)
    inside("mkdir /home/agent/apps/Killer; cd /home/agent/apps/Killer; printf '#!/bin/sh\\npkill python; pkill -9 bash; echo tried > /tmp/killed; exec sleep 7777\\n' > start; chmod +x start")
    check("an app can try it too", until(lambda: inside("cat /tmp/killed") == "tried\n") and back(), problems())
    check("and novum does not notice", web("/")[0] == 200 and inside("pgrep -f core/server/main.py") == core and "novum stopped" not in inside("cat /run/novum/logs/novum.log"), inside("cat /run/novum/logs/novum.log")[-2000:])
    inside("rm -r /home/agent/apps/Killer /home/agent/apps/Root")


def test_chat_restart():
    """Only Chat starts again, as when the agent changes it. What runs in the background goes on."""
    say("lands", ["until [ -e /tmp/land ]; do sleep 0.1; done; echo landed", 0])
    say("halts", ["sleep 64", 0])
    before = [finish(cid)["background"] for cid in ("lands", "halts")]
    inside("sudo kill -9 $(pgrep -of apps/Chat/main.py)")
    until(lambda: web("/apps/Chat/api/chats")[0] != 200)
    until(lambda: web("/apps/Chat/api/chats")[0] == 200)
    check("the chats still have their commands after Chat started again", before == [chat(cid)["background"] for cid in ("lands", "halts")] and all(before), (before, chat("lands")))
    check("and nothing is said of them yet", [chat(cid)["messages"][-1]["role"] for cid in ("lands", "halts")] == ["assistant"] * 2, chat("lands")["messages"])
    inside("touch /tmp/land")
    until(lambda: not chat("lands")["background"])
    told, answer = finish("lands")["messages"][-2:]
    check("the agent is told when one ends, and how", "ended: exit code 0" in told["content"] and told["content"].endswith("landed") and told["attached"][0]["status"] == "exit code 0" and answer["role"] == "assistant", told)
    web("/apps/Chat/api/chats/halts/stop", {})
    check("stop still ends one", until(lambda: not chat("halts")["background"]) and not inside("pgrep -xf 'sleep 64'").strip() and "the user stopped it" in chat("halts")["messages"][-2]["content"], chat("halts")["messages"])
    check("nothing is left of them", not inside("ls /home/agent/apps/Chat/data/background").strip(), inside("ls /home/agent/apps/Chat/data/background"))


def test_restart():
    inside("""mkdir -p /home/agent/apps/Needs /home/agent/apps/s; cd /home/agent/apps; printf '#!/bin/sh\\necho Needs >> /tmp/installs\\n' > Needs/install
printf '#!/bin/sh\\nexec sleep 3333\\n' > Needs/start; printf '#!/bin/sh\\nexec sleep 2222\\n' > s/start; chmod +x */install */start""")
    until(lambda: inside("pgrep -xf 'sleep 3333'").strip() and inside("pgrep -xf 'sleep 2222'").strip())
    say("stopped", ["sleep 63", 600])
    inside("cat /tmp/installs | wc -l > /tmp/before")
    say("cut", ["sleep 61", 600], "echo after restart")
    say("behind", ["sleep 62", 0])
    finish("behind")
    until(lambda: inside("pgrep -xf 'sleep 63'").strip() and inside("pgrep -xf 'sleep 61'").strip())
    web("/apps/Chat/api/chats/stopped/stop", {})
    check("stop stops the command", until(lambda: not chat("stopped")["running"], 5) and not inside("pgrep -xf 'sleep 63'").strip())
    inside("""echo '{"role": "user", "content": "sent before the restart", "for": "both"}' > /home/agent/apps/Chat/data/chats/cut.waiting""")
    pid = inside("pgrep -f apps/Chat/main.py").split()[0]
    inside(f"sudo pkill -f core/server/main.py; kill -9 {pid}; pkill -9 -f 'tools/shell --wait 0'")       # as when the container starts again, in which nothing goes on
    time.sleep(1)
    until(lambda: web("/apps/Chat/api/chats")[0] == 200)
    data = finish("cut")
    said = [m.get("content") for m in data["messages"]]
    check("work goes on after a restart", any("after restart" in s and "exit code" in s for s in said) and any("this command was interrupted" in s for s in said), said)
    check("a waiting message survives a restart", "sent before the restart" in said, said)
    check("the agent is told that a restart interrupted a background command", any("was interrupted. It may still be running. It was: sleep 62" in m["content"] for m in finish("behind")["messages"]), chat("behind"))
    check("a stopped chat stays stopped", chat("stopped")["messages"][-1].get("event") == "stopped" and not chat("stopped")["running"])
    check("what is installed is not installed again", until(lambda: inside("pgrep -xf 'sleep 3333'").strip()) and inside("cat /tmp/before") == inside("cat /tmp/installs | wc -l"), inside("cat /tmp/installs"))
    check("one copy of each start program runs after a restart", until(lambda: len(inside("pgrep -xf 'sleep 2222'").split()) == 1), inside("pgrep -af 'sleep 2222'"))


def test_stopping():
    for n in range(1, 5):
        inside("sudo pkill -9 -f core/server/main.py")
        check(f"novum starts again when it stops, time {n}", back())
    said = log("novum")
    check("the log says so, with the time on every line", "NO TIME" not in said and said.count("novum stopped with exit code 137, starting it again") == 4, said[-3000:])
    inside("cd; mv tools gone; ln -s /nowhere tools; mkdir $'apps/\\xff'; rm layout.json; mkfifo layout.json; sudo pkill -9 -f core/server/main.py")
    time.sleep(1)
    check("nothing in the agent's home keeps it from starting", until(lambda: "it is not a file" in web("/api/views")[1]) and "it was not a folder" in problems().get("/home/agent/tools", ""), problems())
