"""Tests the commands that the agent runs in a chat."""
import json
import time

from harness import (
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


def test_shell():
    say("shell", "pkill -f some_name_nobody_has; echo survived", "false | tail -1", "yes | head -1", "exit 3",
        "sudo touch /core/x || sudo mount -o remount,rw /core || sudo umount /core", "head -c 50000 /dev/zero | tr '\\0' a", "cat; echo not blocked")
    o = outputs("shell")
    check("pkill -f does not kill its own shell", "survived" in o[0], o[0])
    check("a failure inside a pipe is shown", "1 | 0" in o[1], o[1])
    check("a pipe cut by head is not called a failure", o[2].endswith("[exit code 0]"), o[2])
    check("exit codes are passed on", "[exit code 3]" in o[3], o[3])
    check("the core cannot be changed", "[exit code 0]" not in o[4], o[4])
    check("long output is cut", len(o[5]) < 21_000 and "middle cut" in o[5], len(o[5]))
    check("a command that reads input does not hang", "not blocked" in o[6], o[6])
    said = [json.loads(line) for line in inside("/core/built-in/tools/shell --wait 1 'echo begun; sleep 2; echo ended; exit 4'").splitlines()]
    check("the shell answers in JSON, and again when a command in the background ends", [(s["status"][:13], s.get("running"), s.get("content"), s.get("end")) for s in said]
          == [("still running", True, "begun\n", None), ("exit code 4", None, None, "begun\nended")], said)
    said = inside("ulimit -v 200000; /core/built-in/tools/shell --wait 60 'yes | head -c 300M; echo the end'")
    check("output that does not fit in memory is cut too", "middle cut" in said and "y\\nthe end\\n" in said and len(said) < 41_000, said[-500:])
    inside("cd /tmp/shell; touch -d '25 hours ago' 1000000000000000000.txt 1000000000000000000.png notes.txt; touch -d '23 hours ago' 1000000000000000001.txt; /core/built-in/tools/shell true")
    left = inside("cd /tmp/shell; ls 1000000000000000000.* 1000000000000000001.* notes.txt; rm 1000000000000000000.png").splitlines()
    check("output that nothing wrote to for a day is deleted, and no other file", {*left} == {"1000000000000000000.png", "1000000000000000001.txt", "notes.txt"}, left)


def test_look():
    say("look", "printf '\\211PNG\\r\\n\\032\\nrest' > /tmp/q.png; cd /tmp; look q.png; echo after", ["sleep 2; look /tmp/q.png", 0],
        "look /tmp/none.png", "echo text > /tmp/t.png; look /tmp/t.png", "look")
    data, picture = finish("look"), "iVBORw0KGgpyZXN0"
    tools = [m for m in data["messages"] if m["role"] == "tool"]
    kept = "/home/agent/apps/Chat/data/files/look"        # the chat has a copy, because the file can become another picture
    check("look puts the picture with the command that ran it", tools[0].get("images") == [f"{kept}/q.png"] and tools[0]["content"].startswith("after"), tools[0])
    sent = requests("look")
    text = f"<system-message>\nWhat you looked at: {kept}/q.png\n</system-message>"
    check("the model gets it in a user message after the result", [m["role"] for m in sent[1][-2:]] == ["tool", "user"] and "images" not in sent[1][-2] and sent[1][-1]["content"].startswith(text) and sent[1][-1].get("images") == [picture], sent[1][-2:])
    say("look3", {"together": ["look /tmp/q.png", "echo between"]})
    finish("look3")
    both = requests("look3")[1]
    check("and after all the results of that step", [m["role"] for m in both[-4:]] == ["assistant", "tool", "tool", "user"] and both[-1].get("images") == [picture], both[-4:])
    said = [m["content"] for m in tools[2:]]
    check("look says why it cannot show something", all(w in s and "exit code 1" in s for w, s in zip(("not a file", "not a PNG", "Use: look"), said, strict=True)) and not any(m.get("images") for m in tools[1:]), said)
    check("a command in the background shows its picture when it ends", until(lambda: any(m["role"] == "system" and m.get("images") == [f"{kept}/q-2.png"] for m in chat("look")["messages"])), chat("look")["messages"][-3:])
    say("look2", "printf '#!/bin/sh\\necho mine\\n' > /home/agent/tools/look; chmod +x /home/agent/tools/look; look x; rm /home/agent/tools/look", "look x")
    said = outputs("look2")
    check("the agent can have its own look, and go back to the built-in one", said[0].startswith("mine") and "is not a file" in said[1], said)


def test_why():
    say("why", ["echo one", None, "Say one"], ["echo two", 5, 7], "echo three")
    data = finish("why")
    said = [m["tool_calls"][0]["arguments"].get("why") for m in data["messages"] if m.get("tool_calls")]
    check("the reason for a command is kept in the chat", said == ["Say one", 7, None], said)
    check("and changes nothing about how it runs", outputs("why") == [f"{n}\n\n[exit code 0]" for n in ("one", "two", "three")], outputs("why"))


def test_long():
    say("long", "sleep 30 & echo ok")
    said = outputs("long")
    check("a background program does not block", said == ["ok\n\n[exit code 0]"], said)


def test_background():
    say("bg", ["echo begun; until [ -e /tmp/bg ]; do sleep 0.1; done; echo ended; false | true", 1], "echo meanwhile")
    first = outputs("bg")
    behind = chat("bg")["background"]
    check("the chat has it until it ends", len(behind) == 1 and f"pid {behind[0]}," in first[0] and [c["background"] for c in json.loads(web("/apps/Chat/api/chats")[1]) if c["id"] == "bg"] == [True], behind)
    inside("touch /tmp/bg")
    check("a long command goes on in the background", "begun" in first[0] and "still running, pid" in first[0] and "meanwhile" in first[1], first)
    check("the agent is woken when it ends", until(lambda: [m["role"] for m in chat("bg")["messages"]][-2:] == ["system", "assistant"]), chat("bg")["messages"])
    note = finish("bg")["messages"][-2]["content"]
    check("then the chat has it no more", until(lambda: chat("bg")["background"] == []), chat("bg")["background"])
    check("and told how it ended", "exit code 0, but parts of the pipe ended with 1 | 0" in note and "ended" in note and "begun" in note, note)


def test_default_wait():
    say("default", "sleep 30")
    until(lambda: len(chat("default")["messages"]) == 2)        # it is asked to run now
    began = time.time()
    until(lambda: len(chat("default")["messages"]) > 2)
    took = time.time() - began
    check("the default wait is 10 seconds", 9 < took < 14, took)
    web("/apps/Chat/api/chats/default/stop", {})


def test_halt():
    say("halt", ["sleep 61", 0], ["sleep 60", 600])
    until(lambda: inside("pgrep -xf 'sleep 60'").strip())
    web("/apps/Chat/api/chats/halt/stop", {})
    check("stop ends what runs, also in the background", until(lambda: not chat("halt")["running"] and not chat("halt")["background"]) and not inside("pgrep -xf 'sleep 6[01]'").strip())
    m = finish("halt")["messages"]
    check("a stopped chat is told but not woken", "the user stopped it" in str([x["content"] for x in m if x["role"] == "system"]) and m[-1]["content"] == "[stopped by the user]", m)
    say("haltlater", ["sleep 62", 0])
    finish("haltlater")
    web("/apps/Chat/api/chats/haltlater/stop", {})
    check("also when the agent has answered", until(lambda: not chat("haltlater")["background"]) and [x["role"] for x in finish("haltlater")["messages"]][-3:] == ["assistant", "system", "assistant"], chat("haltlater")["messages"])
    say("haltroot", ["echo begun; sudo sleep 64", 600])
    until(lambda: inside("pgrep -xf 'sleep 64'").strip())
    web("/apps/Chat/api/chats/haltroot/stop", {})
    check("stop also ends what runs with sudo", until(lambda: not chat("haltroot")["running"], 5) and not inside("pgrep -xf 'sleep 64'").strip())
    check("no leftovers from finished commands", not [f for f in inside("cat /home/agent/apps/Chat/data/background/*").splitlines() if "sleep 6" in f])
