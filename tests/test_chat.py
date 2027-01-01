"""Tests the chats: what the user and the model get, and what the agent can add to them."""
import json
import re
import threading
import time
import urllib.request
from typing import Any

from harness import (
    PORT,
    VIEWS,
    call,
    chat,
    check,
    finish,
    inside,
    outputs,
    problems,
    requests,
    say,
    send,
    until,
    web,
)


def test_side_by_side():
    say("both", {"together": [["until [ -e /tmp/second ]; do sleep 0.1; done; echo one", 20], "touch /tmp/second; echo two"]})
    o = outputs("both")
    check("the commands of one step run side by side, and their results keep the order", o == ["one\n\n[exit code 0]", "two\n\n[exit code 0]"], o)
    say("longer", {"together": [["sleep 4", 1], "echo next"]})
    o = outputs("longer")
    check("one that takes too long does not stop the others", "still running" in o[0] and "next" in o[1], o)
    say("halted", {"together": [["sleep 71", 600], ["sleep 72", 600]]})
    until(lambda: len(inside("pgrep -xf 'sleep 7[12]'").split()) == 2)
    web("/apps/Chat/api/chats/halted/stop", {})
    o = outputs("halted")
    check("stop ends all of them", len(o) == 2 and not inside("pgrep -xf 'sleep 7[12]'").strip(), o)


def test_edit():
    say("edit", "mkdir -p /home/agent/apps/Chat/data/plugins/c; cd /home/agent/apps/Chat/data/plugins/c; printf '#!/bin/sh\\n[ $CHAT_ID = edit ] && sed -i s/walrus/pelican/ $CHAT_FILE; true\\n' > before; "
        "chmod +x before; echo walrus; echo 'not json' >> /home/agent/apps/Chat/data/chats/edit.jsonl")
    data = finish("edit")
    check("a plugin can edit the chat before the model reads it", "pelican" in requests("edit")[-1][-1]["content"], requests("edit")[-1][-2:])
    check("a broken line in the chat is skipped", data["messages"][-1]["content"] == "done", data)
    wrong = "Line 3 of /home/agent/apps/Chat/data/chats/edit.jsonl is not a JSON object"
    check("and the agent is told at once", wrong in requests("edit")[-1][-1]["content"] and wrong in data["problems"]["chats/edit"], data["problems"])
    inside("sed -i '/^not json$/d' /home/agent/apps/Chat/data/chats/edit.jsonl")
    check("until it is right", until(lambda: "chats/edit" not in chat("edit")["problems"]), chat("edit")["problems"])


def test_for():
    """Each message says who gets it."""
    file = "/home/agent/apps/Chat/data/chats/for.jsonl"
    inside(f"""printf '%s\\n' '{{"role": "user", "content": "the old plan", "for": "user"}}' '{{"role": "system", "from": {{"app": "Chat"}}, "content": "a secret handshake", "for": "model"}}' '{{"role": "system", "from": {{"app": "Chat"}}, "content": "They planned a lot.", "for": "both"}}' > {file}""")
    say("for", "echo one")
    data, sent = finish("for"), json.dumps(requests("for")[-1])
    check("the model gets what is for it or for both", "a secret handshake" in sent and "They planned a lot." in sent and "the old plan" not in sent and '"for"' not in sent, sent[-900:])
    check("the page gets all of them, and can tell", [m["for"] for m in data["messages"]] == ["user", "model", *["both"] * 5], data["messages"])
    found = [json.loads(web(f"/apps/Chat/api/chats?find={w}")[1]) for w in ("old%20plan", "handshake")]
    check("only what the user sees is searched and gives the title", [[c["id"] for c in f] for f in found] == [["for"], []] and any(c["title"] == "the old plan" for c in json.loads(web("/apps/Chat/api/chats")[1])), found)
    inside(f"""echo '{{"role": "user", "content": "for nobody"}}' >> {file}""")
    check("one that does not say it is a mistake, and the chat says so", 'Every message needs "for"' in (chat("for")["error"] or ""), chat("for")["error"])
    inside(f"""sed -i '$d' {file}; echo '{{"role": "system", "for": "both", "content": "from nobody"}}' >> {file}""")
    check("so is a system message that does not say who sent it", 'Every system message needs "from"' in (chat("for")["error"] or ""), chat("for")["error"])
    inside(f"rm {file}")


def test_waiting():
    say("wait", ["sleep 7; echo slept", 600])
    until(lambda: chat("wait")["messages"])
    web("/apps/Chat/api/chats/wait", {"role": "user", "content": "one more thing"})
    check("a message sent during work is shown as waiting", [m["content"] for m in chat("wait")["waiting"]] == ["one more thing"])
    data = finish("wait")
    going = inside("pgrep -xf 'sleep 7'").strip()
    check("and is read at once, while the command goes on", going and "the user sent a message" in data["messages"][2]["content"] and [m["role"] for m in data["messages"]] == ["user", "assistant", "tool", "user", "assistant"] and not data["waiting"], data["messages"])
    check("and the command still finishes", until(lambda: any(m["role"] == "system" and "slept" in m["content"].split("The end of it:")[-1] for m in chat("wait")["messages"])), chat("wait")["messages"])


def test_names():
    """A chat can be named, and deleted while it works."""
    def listed():
        return {c["id"]: c["title"] for c in json.loads(web("/apps/Chat/api/chats")[1])}
    say("named", "echo one")
    finish("named")
    web("/apps/Chat/api/chats/named/about", {"title": " My \n chat "})
    check("a chat can have a name", listed()["named"] == "My chat" and json.loads(inside("cat /home/agent/apps/Chat/data/chats/named.json"))["title"] == "My chat", listed())
    web("/apps/Chat/api/chats/named/about", {"title": ""})
    check("without one, it is called after its first words", listed()["named"] == '["echo one"]', listed())
    inside("sed -i 's/echo one/echo two/' /home/agent/apps/Chat/data/chats/named.jsonl")
    check("also when somebody edits those", listed()["named"] == '["echo two"]', listed())
    check("a chat that is not there cannot be named", web("/apps/Chat/api/chats/nobody/about", {"title": "x"})[0] == 400 and "nobody" not in inside("ls /home/agent/apps/Chat/data/chats"))
    web("/apps/Chat/api/chats/named/about", {"title": "again"})
    web("/apps/Chat/api/chats/named_side_1", {"role": "user", "content": '[["sleep 66", 600]]', "side_of": "named"})
    say("named", ["sleep 65; touch /tmp/named", 600], "touch /tmp/named")
    until(lambda: inside("pgrep -xf 'sleep 66'").strip() and inside("pgrep -f 'sleep 65'").strip())
    web("/apps/Chat/api/chats/named/delete", {})
    check("deleting a chat ends what it does", until(lambda: not inside("pgrep -xf 'sleep 6[56]'").strip(), 5), inside("pgrep -af 'sleep 6'"))
    time.sleep(1)
    check("and leaves nothing of it or its side chats", not {"named", "named_side_1"} & {*listed()} and "named" not in inside("ls /home/agent/apps/Chat/data/chats; ls /tmp/named 2>/dev/null"), listed())
    say("named", "echo two")
    check("its id can be used again", len(finish("named")["messages"]) == 4 and listed()["named"] == '["echo two"]', chat("named"))


def test_history():
    """What the list of chats says about each, and how it is searched."""
    chats, folder = "/apps/Chat/api/chats", "/home/agent/apps/Chat/data/chats"
    def listed():
        return {c["id"]: c for c in json.loads(web(chats)[1])}
    def found(words):
        return {c["id"]: c["text"] for c in json.loads(web(f"{chats}?find={words}")[1])}
    inside(f"""echo '{{"role": "user", "content": "from long ago", "for": "both"}}' > {folder}/ago.jsonl; touch -d 2020-01-02 {folder}/ago.jsonl""")
    ago = listed()["ago"]
    check("a chat that says nothing about itself is an old one that was opened", not ago["unseen"] and not ago["error"] and time.gmtime(ago["time"] / 1000).tm_year == 2020, ago)
    say("list", "echo a Walrus in the harbour; echo out$((40+2))put")
    finish("list")
    say("list2", ["sleep 73", 600])
    until(lambda: inside("pgrep -xf 'sleep 73'").strip())
    begun = listed()["list2"]["time"]
    check("a chat that finished is unseen", listed()["list"]["unseen"] and not listed()["list2"]["unseen"], listed())
    web(f"{chats}/list/about", {"unseen": False})
    check("until the user opens it", not listed()["list"]["unseen"] and "unseen" not in json.loads(inside(f"cat {folder}/list.json")), listed()["list"])
    inside(f"""echo '{{"role": "system", "from": {{"app": "Chat"}}, "content": "news", "for": "model", "time": 9999999999999}}' >> {folder}/list2.jsonl; touch {folder}/list.jsonl""")
    order = [c for c in listed() if c in ("ago", "list", "list2")]
    check("a chat keeps its place while it works, and the latest is first", order == ["list2", "list", "ago"] and listed()["list2"]["time"] == begun, (order, begun, listed()["list2"]))
    web(f"{chats}/list2/stop", {})
    finish("list2")
    check("one that the user stopped is not unseen", not listed()["list2"]["unseen"], listed()["list2"])
    check("all the words are found, in any order", "Walrus" in found("harbour%20WALRUS").get("list", ""), found("harbour%20WALRUS"))
    check("what a command printed is not searched, only what was said", not found("out42put") and not found("%20"), found("out42put"))
    web(f"{chats}/list_side_1", {"role": "user", "content": '["echo ostrich"]', "side_of": "list"})
    finish("list_side_1")
    check("what was said in a side chat is found in its chat", [*found("ostrich")] == ["list"], found("ostrich"))
    web(f"{chats}/list/about", {"title": "Zebra"})
    check("a name is found too", found("zebra") == {"list": ""}, found("zebra"))


def test_senders():
    """Apps, programs and other chats send messages under their own name."""
    def told(cid, text, **more):
        return web(f"/apps/Chat/api/chats/{cid}", {"role": "system", "content": text, **more})
    inside("mkdir -p /home/agent/apps/Garden/views; echo '<title>Garden</title>' > /home/agent/apps/Garden/views/main.html")
    say("other")
    finish("other")
    sent = [told("senders", "It is dry", **{"from": {"app": "Garden"}})[0], told("senders", "The backup failed", **{"from": {"program": "backup"}})[0], told("senders", "The flights are booked", **{"from": {"chat": "other"}})[0]]
    data, asked = finish("senders"), str(requests("senders")[-1][1:])
    check("the agent answers, and is told who sent it", sent == [200] * 3 and data["messages"][-1]["role"] == "assistant" and all(w in asked for w in (
        "The app Garden sent this:\\nIt is dry", "The program backup sent this:\\nThe backup failed", "The chat other, which is /home/agent/apps/Chat/data/chats/other.jsonl, sent this:\\nThe flights are booked")), asked)
    check("the page gets who sent it beside the words", next((m["from"], m["content"]) for m in data["messages"] if m["role"] == "system") == ({"app": "Garden"}, "It is dry"), data["messages"])
    check("the chat is called after it, and found by it", any(c["title"] == "It is dry" for c in json.loads(web("/apps/Chat/api/chats")[1])) and "senders" in web("/apps/Chat/api/chats?find=flights")[1])
    before = len(data["messages"])
    told("senders", "Watered", **{"from": {"app": "Garden"}, "for": "user"})
    time.sleep(1)
    data = finish("senders")
    check("what is only for the user wakes nobody", [m["content"] for m in data["messages"][before:]] == ["Watered"] and next(c["unseen"] for c in json.loads(web("/apps/Chat/api/chats")[1]) if c["id"] == "senders"), data["messages"][before:])
    send("senders", "[]")
    finish("senders")
    check("and the agent never sees it", "Watered" not in str(requests("senders")[-1]), requests("senders")[-1])
    wrong: dict[str, dict[str, Any]] = {"nobody": {}, "an app that is not there": {"from": {"app": "Nothing"}}, "a chat that is not there": {"from": {"chat": "nothing"}}, "two": {"from": {"app": "Garden", "chat": "other"}}, "a word": {"from": "Garden"}}
    answers = {k: told("senders", "x", **more) for k, more in wrong.items()}
    check("a message has to say who it is from", all(a[0] == 400 for a in answers.values()), answers)
    why = inside("""curl -s --json '{"role": "system", "from": {"app": "Nothing"}, "content": "x"}' http://localhost:4100/apps/Chat/api/chats/senders""")
    check("and is told what is wrong", "There is no app Nothing" in why, why)
    check("the user has no such name", send("senders", "x", **{"from": {"app": "Garden"}}) == 400 and web("/apps/Chat/api/chats/senders", {"content": "x"})[0] == 400)
    inside("rm -r /home/agent/apps/Garden")


def test_sent_files():
    api = f"http://127.0.0.1:{PORT}/apps/Chat/api/chats"
    def put(cid, name, content, kind="application/octet-stream"):
        req = urllib.request.Request(f"{api}/{cid}/files/{name}", content, {"Content-Type": kind})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)["path"]
    folder = "/home/agent/apps/Chat/data/files/sent"
    one, two, up = put("sent", "my%20notes.txt", b"one"), put("sent", "my%20notes.txt", b"two"), put("sent", "..%2F..%2Fup", b"up")
    check("files with the same name are both kept", [one, two] == [f"{folder}/my notes.txt", f"{folder}/my notes-2.txt"] and inside(f"cat '{one}' '{two}'") == "onetwo", (one, two))
    check("a name cannot lead out of the folder", up.startswith(f"{folder}/") and up.count("/") == folder.count("/") + 1, up)
    picture = put("sent", "p.png", b"\x89PNG\r\n\x1a\nrest")
    check("only what was sent in this chat goes with a message", send("sent", "x", attached=[{"file": "/etc/passwd"}]) == send("other", "x", attached=[{"file": one}]) == send("sent", "x", attached=[{"picture": picture, "small": "/etc/passwd"}]) == 400)
    came = [{"file": one}, {"picture": picture}]
    send("sent", "", attached=came)
    data, last = finish("sent"), requests("sent")[-1][-2:]
    check("the agent is told where they are, and sees the pictures", last[0]["role"] == "user" and f"next message:\n{one}\n{picture}\n</system-message>" in last[0]["content"] and last[1]["images"] == ["iVBORw0KGgpyZXN0"], last)
    sent = {**data["messages"][0], "time": 0}
    check("the chat has what the user sent in one message", sent == {"role": "user", "for": "both", "content": "", "attached": came, "time": 0} and data["messages"][1]["role"] == "assistant", data["messages"])
    send("sent", "", attached=[{"file": one}])
    finish("sent")
    last = requests("sent")[-1][-2:]
    check("a file without words or a picture has nothing else for the model", last[0]["role"] == "assistant" and last[1]["content"].startswith(f"<system-message>\nThe user sent these files:\n{one}\n</system-message>"), last)
    title = next(c["title"] for c in json.loads(web("/apps/Chat/api/chats")[1]) if c["id"] == "sent")
    check("a chat that begins without words is called after its files", title == "my notes.txt, p.png", title)
    web("/apps/Chat/api/chats/sent/delete", {})
    check("they are deleted with the chat", "No such file" in inside(f"ls {folder}"))


def test_side():
    say("trunk", "echo one", ["sleep 6; echo slow", 600])
    until(lambda: len(chat("trunk")["messages"]) == 4)      # the second command runs now
    before = chat("trunk")["messages"]
    web("/apps/Chat/api/chats/trunk_side_1", {"role": "user", "content": '["echo aside"]', "side_of": "trunk"})
    side = finish("trunk_side_1")["messages"]
    check("a side chat begins with all that the other chat holds", side[:4] == before, side)
    check("a command that still runs there is closed here", side[4]["role"] == "tool" and "runs in the other chat" in side[4]["content"], side[4])
    check("a message marks where the side chat starts", side[5]["role"] == "system" and side[5].get("event") == "side" and "/home/agent/apps/Chat/data/chats/trunk.jsonl" in side[5]["content"], side[5])
    check("and it answers what was asked there", [m["role"] for m in side[6:]] == ["user", "assistant", "tool", "assistant"] and side[8]["content"].startswith("aside") and side[9]["content"] == "done", side[6:])
    web("/apps/Chat/api/chats/trunk_side_1", {"role": "user", "content": "and one more", "side_of": "trunk"})
    more = finish("trunk_side_1")["messages"]
    check("the next message goes on in it", len(more) == len(side) + 2 and sum(m.get("event") == "side" for m in more) == 1, more)
    trunk = finish("trunk")["messages"]
    check("the other chat goes on by itself", trunk[:4] == before and [m["role"] for m in trunk[4:]] == ["tool", "assistant"] and "aside" not in json.dumps(trunk), trunk)
    own = [json.loads(line) for line in inside("cat /home/agent/apps/Chat/data/chats/trunk_side_1.jsonl").splitlines()]
    check("its file has only what is its own, and where it goes on from", own[0] == {"side_of": "trunk", "until": before[3]["time"]} and [m["content"] for m in own[1:]] == [m["content"] for m in more[4:]], own)
    inside("""cd /home/agent/apps/Chat/data/chats; (echo '{"role": "system", "from": {"app": "Chat"}, "content": "short", "for": "both"}'; tail -n +5 trunk.jsonl) > /tmp/short; cat /tmp/short > trunk.jsonl""")
    check("it still knows where that was when the other chat was made shorter", [m["content"] for m in chat("trunk_side_1")["messages"]] == ["short"] + [m["content"] for m in more[4:]], chat("trunk_side_1")["messages"])
    wrong = [send("alone_side_1", "hello", side_of=source) for source in ("nothing", "../trunk", 7)]
    check("a chat that is not there has no side chats", wrong == [400] * 3 and not chat("alone_side_1")["messages"], wrong)


def test_from_side():
    """What came out of a side chat goes to the chat that it belongs to."""
    def tell(text):
        status = send("asker", text, attached=[{"chat": "asker_side_1"}])
        found: dict[str, Any] = next((m["attached"][0] for m in reversed(finish("asker")["messages"]) if "attached" in m), {})
        return status, found, "\n\n".join(m["content"] for m in requests("asker")[-1] if m["role"] == "user")
    say("asker")
    near = finish("asker")["messages"][-1]["time"]
    web("/apps/Chat/api/chats/asker_side_1", {"role": "user", "content": '["echo one > /tmp/asker"]', "side_of": "asker", "about": {"words": "some words", "time": near}})
    finish("asker_side_1")
    side = chat("asker")["sides"]
    check("a chat lists its side chats", [(s["id"], s["words"], s["about"], s["at"], s["talk"]) for s in side] == [("asker_side_1", "some words", near, 2, [{"asked": '["echo one > /tmp/asker"]', "answer": "done"}])], side)
    check("the agent knows there what it is about", "from your answer to “[]”:\n> some words" in chat("asker_side_1")["messages"][2]["content"], chat("asker_side_1")["messages"])
    status, found, sent = tell("")
    check("the other chat is told the words, what was said and done, and where all of it is", status == 200 and all(x in sent for x in ("> some words", 'User: ["echo one > /tmp/asker"]\nYou: done', "- echo one > /tmp/asker", "/chats/asker_side_1.jsonl", "expects a reply")), sent)
    web("/apps/Chat/api/chats/asker_side_1", {"role": "user", "content": "[]"})
    finish("asker_side_1")
    status, found, sent = tell("and this")
    check("the next time only what is new, before what the user writes with it", found["questions"] == 1 and "echo one" not in sent.split("up to question 1")[-1] and "</system-message>\n\nand this" in sent, (found, sent))
    check("a side chat of another chat is not taken", send("trunk", "x", attached=[{"chat": "asker_side_1"}]) == 400)


def test_pictures():
    say("pics", "printf '\\211PNG\\r\\n\\032\\nrest' > /tmp/p.png; mkdir -p /home/agent/apps/Chat/data/files/pics; cp /tmp/p.png /home/agent/apps/Chat/data/files/pics; mkdir -p /home/agent/apps/Chat/data/plugins/eye; cd /home/agent/apps/Chat/data/plugins/eye; "
        "printf '#!/bin/sh\\n[ $CHAT_ID = pics ] || exit 0\\necho \\047{\"role\":\"system\",\"from\":{\"app\":\"Chat\"},\"for\":\"model\",\"content\":\"picture\",\"attached\":[{\"picture\":\"/home/agent/apps/Chat/data/files/pics/p.png\"},{\"picture\":\"/tmp/gone.png\"}]}\\047 >> $CHAT_FILE\\nrm after\\n' > after; chmod +x after")
    data = finish("pics")
    check("the chat has it", any("picture" in a for m in data["messages"] for a in m.get("attached", [])), data)
    sent: dict[str, Any] = next((m for m in requests("pics")[-1] if "<system-message>\npicture\n" in m["content"]), {})
    check("a plugin can show the model a picture", sent.get("images") == ["iVBORw0KGgpyZXN0"], sent)
    check("a missing picture is explained", "[picture not shown, it is gone, or too long ago: /tmp/gone.png]\n</system-message>" in sent.get("content", ""), sent)
    check("the page can show the picture", web("/apps/Chat/api/chats/pics/pictures/p.png")[0] == 200)
    check("the page cannot get other files", all(web(f"/apps/Chat/api/chats/pics/pictures/{name}")[0] == 404 for name in ("..%2f..%2fchats%2fpics.jsonl", "no.png")))


def test_read_along():
    inside(r"""mkdir -p /home/agent/providers; cat > /home/agent/providers/slowly << 'EOF'
#!/bin/sh
[ "$1" = --list ] && echo one && exit
[ "$1" = --about ] && echo '{"limit": 1000}' && exit
[ "$1" = plain ] && echo '{"message": {"role": "assistant", "content": "all at once"}}' && exit
cat > /dev/null
[ "$1" = busy ] && [ ! -e /tmp/was-busy ] && touch /tmp/was-busy && echo '{"text": "void"}' && echo 'It is busy.
503' >&2 && exit 5
[ "$1" = busy ] && echo '{"message": {"role": "assistant", "content": "not busy now"}}' && exit
if [ "$1" = calls ]; then echo '{"calling": "shell"}'; echo '{"arguments": "{\\"command\\": \\"echo"}'; until [ -e /tmp/go-on ]; do sleep 0.1; done; fi
[ "$1" = calls ] && echo '{"message": {"role": "assistant", "content": "I run", "tool_calls": [{"name": "shell", "arguments": {"command": "touch /tmp/half"}}]}, "cut": "length"}' && exit
echo '{"thinking": "h"}'; echo '{"thinking": "m"}'; echo '{"news": 1}'; echo '{"text": "One "}'; echo '{"text": "two"}'
if [ "$1" = sleeps ]; then sleep 1919; fi
until [ -e /tmp/go-on ]; do sleep 0.1; done
echo '{"message": {"role": "assistant", "content": "One two three", "thinking": "hm"}, "usage": {"in": 5, "cached": 4, "out": 3, "service": {"cost": 0.1}}}'
EOF
chmod +x /home/agent/providers/slowly""")
    def news(cid, after=""):
        return json.loads(web(f"/apps/Chat/api/chats/{cid}?after={after}")[1])
    def ask_slowly(cid, model):
        inside(f"""echo '{{"provider": "slowly", "model": "{model}"}}' > /home/agent/apps/Chat/data/chats/{cid}.json""")
        web(f"/apps/Chat/api/chats/{cid}", {"role": "user", "content": "count"})
    whole = {"thinking": "hm", "text": "One two", "calls": [], "again": ""}
    ask_slowly("busy", "busy")
    check("when a service is busy, the half answer is gone, and the user can see why it takes longer", until(lambda: (news("busy")["draft"] or {}) == {**whole, "thinking": "", "text": "", "again": "It is busy.\n503"}), news("busy"))
    ask_slowly("calls", "calls")
    check("a command can be read while it is written", until(lambda: (news("calls")["draft"] or {}).get("calls") == [{"name": "shell", "arguments": '{"command": "echo'}]), news("calls"))
    ask_slowly("along", "one")
    check("an answer can be read while it is written", until(lambda: news("along")["draft"] == whole), news("along"))
    check("and is not in the chat yet", [m["role"] for m in chat("along")["messages"]] == ["user"], chat("along"))
    mark, began = news("along")["mark"], time.time()
    said = news("along", mark)
    check("who asks for what is new waits a moment for it, and gets no message again", said["mark"] == mark and (said["from"], said["messages"]) == (1, []) and time.time() - began > 0.9, (said, time.time() - began))
    said = json.loads(web("/apps/Chat/api/chats/along?after=1-other-5")[1])
    check("who has something else gets all", (said["from"], len(said["messages"])) == (0, 1), said)
    threading.Timer(0.3, inside, ["touch /tmp/go-on"]).start()
    until(lambda: news("along", mark)["mark"] != mark)
    said = news("along", mark)
    check("it gets what is new", said["from"] == 1 and [m["content"] for m in said["messages"]] == ["One two three"], said)
    data = finish("along")
    check("the last line of the provider is the message", (data["messages"][-1]["content"], data["messages"][-1]["thinking"], len(data["messages"])) == ("One two three", "hm", 2) and news("along")["draft"] is None, data)
    check("what it took is counted", {k: v for k, v in data["stats"].items() if k != "seconds"} == {"steps": 1, "tokens_in": 5, "tokens_cached": 4, "tokens_out": 3} and '"service": {"cost": 0.1}' in inside("cat /home/agent/apps/Chat/data/steps.jsonl"), data["stats"])
    check("an answer that was cut off says so, and nothing of it is run", [m["content"] for m in finish("calls")["messages"][1:]] == ["I run\n\n[cut off here: length]"] and not inside("ls /tmp/half 2> /dev/null"), chat("calls"))
    ask_slowly("halfway", "sleeps")
    until(lambda: news("halfway")["draft"] == whole)
    web("/apps/Chat/api/chats/halfway/stop", {})
    check("stop ends it in the middle", until(lambda: not chat("halfway")["running"], 5) and not inside("pgrep -xf 'sleep 1919'").strip())
    data = chat("halfway")
    check("and what was written stays", [(m["content"], m.get("thinking")) for m in data["messages"][1:]] == [("One two", "hm"), ("The user pressed stop here.", None)] and data["messages"][-1]["event"] == "stopped" and not data["error"], data)
    ask_slowly("at-once", "plain")
    check("a busy service is asked again after a moment", finish("busy")["messages"][-1]["content"] == "not busy now" and not chat("busy")["error"], chat("busy"))
    check("a provider can give it all at once", finish("at-once")["messages"][-1]["content"] == "all at once", chat("at-once"))


def test_refused():
    say("refused", "mkdir -p /home/agent/apps/Chat/data/plugins/big; cd /home/agent/apps/Chat/data/plugins/big; printf '#!/bin/sh\\n[ $CHAT_ID = refused ] && echo TOO-\"\"ODD; true\\n' > before; chmod +x before",
        "rm -r /home/agent/apps/Chat/data/plugins/big", "true")
    data = finish("refused")
    last = [r[-1]["content"] for r in requests("refused")]
    check("the loop survives a plugin the model refuses", data["messages"][-1]["content"] == "done" and not data["error"], data["error"])
    check("the agent is told why", any("left out of this step" in t and "odd prompt" in t for t in last), last)
    check("the problem goes away once repaired", "the last step" not in data["problems"], data["problems"])
    say("refused2", "echo a long enough start that the title of this chat does not have it", "echo TOO-ODD")
    error = finish("refused2")["error"] or ""
    check("a chat that is itself refused shows what the service said first", error.startswith("Ollama does not accept this: odd prompt\n"), error)
    row = next(c for c in json.loads(web("/apps/Chat/api/chats")[1]) if c["id"] == "refused2")
    check("the list of chats says so too", row["error"] == error and not row["running"], row)
    inside("sed -i s/TOO-ODD/too-odd/ /home/agent/apps/Chat/data/chats/refused2.jsonl")
    web("/apps/Chat/api/chats/refused2/retry", {})
    data = finish("refused2")
    check("it can go on from there when that is repaired", data["error"] is None and [m["content"] for m in data["messages"] if m["role"] == "user"] == [data["messages"][0]["content"]] and data["messages"][-1]["content"] == "done", data)
    web("/apps/Chat/api/chats/refused2/retry", {})
    check("and not when all is answered", len(finish("refused2")["messages"]) == len(data["messages"]))


def test_too_long():
    file = "/home/agent/apps/Chat/data/chats/long.jsonl"
    say("long", "echo TOO-BIG")
    data = finish("long")
    wrong = data["problems"].get("the length of chats/long", "")
    check("a chat that is too long for its model says so", (data["error"] or "").startswith("This chat is too long for this model."), data["error"])
    check("and is a problem of its own, which says how to make room", file in wrong and "/chats/long/retry" in wrong, data["problems"])
    how = re.findall(r"```bash\n(/core/\S+/make-room .*?)```", inside("cat /core/built-in/apps/Chat/README.md"), re.DOTALL)[0]
    inside(f"sed -i 's/echo TOO-BIG/echo a lot/' {file}")       # room is not made in what the user said
    inside(how.replace("FILE", file).replace("SUMMARY", 'They printed "something large".\nAnd {more}}.'))
    web("/apps/Chat/api/chats/long/retry", {})
    data = finish("long")
    check("with a summary in place of what was there, it goes on", data["messages"][-1]["content"] == "done" and not data["error"] and "the length of chats/long" not in data["problems"], data)
    sent = requests("long")[-1]
    check("the model has what the user said and the summary", sent[1]["role"] == "user" and all(words in sent[1]["content"] for words in ("echo a lot", 'They printed "something large".\nAnd {more}}.')), sent[1:])


def test_nearly_full():
    """The plugin that comes with Chat. The model takes 120 tokens, and each step is 110."""
    def told(*commands):
        say("full", *commands)
        finish("full")
        return requests("full")[-1][-1]["content"]
    mine = "/home/agent/apps/Chat/data/plugins/nearly-full"
    inside("""echo '{"provider": "ollama", "model": "levels"}' > /home/agent/apps/Chat/data/chats/full.json""")
    said = told("echo one")
    check("the agent is told when a chat is nearly full, and what to do", "this chat was 91% full" in said and "/chats/full.jsonl" in said, said)
    room = re.findall(r"\n(\S+/make-room .*?\nEOF\n)", said, re.DOTALL)[0]
    check("it needs a summary", "Nothing was changed" in inside(room.replace("<<", "2>&1 <<")), room)
    room = room.replace("[what is done]", "[what is done] It printed one.")
    inside(f"cat > /tmp/room.sh <<'END'\n{room}END")
    say("full", "sh /tmp/room.sh; rm /tmp/room.sh")
    messages, sent = finish("full")["messages"], requests("full")[-1]
    check("what it is told to run makes room, and it is not told again at once", "It printed one." in str(sent) and "% full" not in str(sent) and not any(m["role"] == "assistant" for m in sent), sent)
    check("the user still has all of it", sum(m["role"] == "assistant" and m["for"] == "user" for m in messages) >= 3, messages)
    check("a plugin of the agent with the same name is used instead", "nearly over" in (said := told(f"mkdir -p {mine}; printf '#!/bin/sh\\n[ $CHAT_ID != full ] || echo nearly over\\n' > {mine}/before; chmod +x {mine}/before", "true")) and "91% full" not in said, said)
    check("and an empty one turns it off", "full" not in (said := told(f"rm {mine}/before", "echo two")), said)
    inside(f"rm -r {mine}")


def test_hooks():
    say("hooks", "mkdir -p /home/agent/apps/Chat/data/plugins/a /home/agent/apps/Chat/data/plugins/b; cd /home/agent/apps/Chat/data/plugins; echo 'Always say moo.' > a/prompt.md; "
        "printf '#!/bin/sh\\necho used $TOKENS_USED of $TOKENS_LIMIT\\n' > a/before; printf '#!/bin/sh\\necho $CHAT_ID >> /tmp/after\\n' > a/after; "
        "printf '#!/bin/sh\\necho oh no >&2; exit 4\\n' > b/before; chmod +x */before */after", "echo two")
    data = finish("hooks")
    last = requests("hooks")[-1]
    check("prompt.md is added to the instructions", "Always say moo." in last[0]["content"])
    check("what before prints comes last", "used 110 of 1000" in last[-1]["content"], last[-1])
    check("a broken plugin is reported to the agent", "plugins/b/before: exit code 4: oh no" in last[-1]["content"], last[-1])
    check("a broken plugin is reported on the page", "plugins/b/before" in data["problems"], data["problems"])
    check("a broken plugin does not stop the chat", data["messages"][-1]["content"] == "done" and not data["error"], data["error"])
    check("after runs", "hooks" in inside("cat /tmp/after"))
    inside("rm -r /home/agent/apps/Chat/data/plugins/b")


def test_tools():
    say("tools", "cd /home/agent/tools; printf '#!/bin/sh\\n# Says hi. Use: greet NAME\\necho hi $1\\n' > greet; chmod +x greet; "
        "printf '#!/usr/bin/python3\\n\"\"\"\\nAdds. Use: add 1 2\\n\"\"\"\\nimport os\\n' > add; printf 'import os\\n' > bare; chmod +x bare; head -c 5000 /dev/urandom > junk; "
        "(printf '# '; head -c 9000 /dev/zero | tr '\\0' z) > long", "greet Larry")
    o, system = outputs("tools"), requests("tools")[-1][0]["content"]
    check("a tool runs by its name", o[1].startswith("hi Larry"), o[1])
    check("tools are described in every chat", "- greet: Says hi. Use: greet NAME\n" in system and "- add: Adds. Use: add 1 2 (cannot run" in system, system[-1500:])
    check("a tool without a comment is pointed out", "- bare: (no description" in system and "- junk: " in system)
    check("a long description is cut", "z" * 290 in system and "z" * 310 not in system)
    inside("cd /home/agent/tools; rm add bare junk long")


def test_help():
    """What every chat says is there, and works as it says."""
    before = open("core/help/start-here.md").read()
    pages = re.findall(r"/core/help/[\w-]+\.md", before)
    check("every page that the system message names is there", sorted(pages) == inside("ls /core/help/*.md | grep -v start-here").split(), pages)
    inside(re.findall(r"```bash\n(.*?)```", inside("cat /core/help/apps.md"), re.DOTALL)[0])
    check("the app example works", until(lambda: json.loads(call("Disk/api/space")[1])["free"] > 0) and "novum.api" in web("/apps/Disk/views/main.html", port=VIEWS)[1] and not [k for k in problems() if "Disk" in k], problems())
    inside("printf '#!/bin/sh\\n# biggest FOLDER: the ten largest files\\n' > /home/agent/tools/biggest; chmod +x /home/agent/tools/biggest")
    say("help", "log --help", "secrets --help")
    data = finish("help")
    system = requests("help")[-1][0]["content"]
    check("each tool is in the system message with its first comment, but for the shell", all(f"\n- {t}: " in system for t in ("biggest: biggest FOLDER", "log", "secrets")) and "- shell: " not in system, system[-900:])
    said = outputs("help")
    check("log and secrets say how to use them", "log --problem TEXT" in said[0] and "secrets NAME" in said[1] and not data["problems"], said)


def test_system_messages():
    """Many models take only one system message, at the top."""
    sent = [json.loads(r) for r in inside("cat /tmp/requests.jsonl").splitlines()]
    wrong = [r for r in sent if [i for i, m in enumerate(r) if m["role"] == "system"] != [0]]
    check("the model gets one system message, at the top", sent and not wrong, wrong[:1])
    woken: list[dict[str, Any]] = next((r for r in requests("bg") if "ended: exit code" in r[-1]["content"]), [{}, {}])
    check("a message from the core after an answer is a user message in tags", [m.get("role") for m in woken[-2:]] == ["assistant", "user"] and woken[-1]["content"].startswith("<system-message>\nThe command with pid"), woken[-2:])
    last = requests("hooks")[-1][-1]
    check("what before prints is added to the message before it, in tags", last["role"] == "tool" and last["content"].startswith("two\n\n[exit code 0]\n\n<system-message>\n") and last["content"].endswith("\n</system-message>"), last)
    check("and is not saved in the chat", "<system-message>" not in inside("cat /home/agent/apps/Chat/data/chats/hooks.jsonl /home/agent/apps/Chat/data/chats/bg.jsonl"))
