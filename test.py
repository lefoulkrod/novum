"""Tests the core in a throwaway container, with a fake model that runs the commands it is sent.

  python3 test.py
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any

NAME, PORT, VIEWS = "novum-test", 4150, 4159
ENV = {**os.environ, "NOVUM_NAME": NAME, "NOVUM_PORT": str(PORT), "NOVUM_APPS": f"{PORT + 1}-{PORT + 9}",
       "OLLAMA_URL": "http://127.0.0.1:9999", "MODEL": "fake"}
# A user message that is a JSON list of commands is a script: the fake model runs them in order, then says "done".
# A command can be [command, wait, why], and {"together": [...]} is several in one step.
FAKE = r'''
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
class H(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            out = {"model_info": {"fake.context_length": 1000}, "capabilities": [] if body["model"] == "blind" else ["vision"]}
        else:
            open("/tmp/requests.jsonl", "a").write(json.dumps(body["messages"]) + "\n")
            if "TOO-BIG" in json.dumps(body["messages"]):
                self.send_response(400); self.end_headers(); self.wfile.write(b"prompt too long"); return
            todo, ran = [], 0
            for m in body["messages"]:
                if m["role"] == "user" and m["content"].startswith("["): todo, ran = json.JSONDecoder().raw_decode(m["content"])[0], 0
                elif m["role"] == "tool": ran += 1
            m = {"role": "assistant", "content": "done"}
            if ran < len(todo): m = {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "shell", "arguments": dict(zip(("command", "wait", "why"), c if isinstance(c, list) else [c]))}} for c in ([todo[ran]] if not isinstance(todo[ran], dict) else todo[ran]["together"])]}
            out = {"message": m, "prompt_eval_count": 100, "eval_count": 10}
        data = json.dumps(out).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def log_message(self, *a): pass
ThreadingHTTPServer(("127.0.0.1", 9999), H).serve_forever()
'''
failed: list[str] = []


def check(what, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"\n      {detail}"), flush=True)
    if not ok:
        failed.append(what)


def compose(*args):
    subprocess.run(["docker", "compose", "-f", "compose.yaml", "-p", NAME, *args], env=ENV, check=True, capture_output=True)


def inside(script, code="bash"):
    r = subprocess.run(["docker", "exec", "-i", NAME, code, "-"] if code != "bash" else ["docker", "exec", "-i", NAME, "bash"],
                       input=script, capture_output=True, text=True)
    return r.stdout + r.stderr


def web(path, body=None, kind="application/json", port=PORT):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode() if body is not None else None, {"Content-Type": kind})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def until(test, wait=20):
    end = time.time() + wait
    while time.time() < end:
        try:
            if value := test():
                return value
        except (OSError, ValueError):
            pass
        time.sleep(0.2)
    return None


def chat(cid):
    return json.loads(web(f"/api/chats/{cid}")[1])


def say(cid, *commands):
    web(f"/api/chats/{cid}", {"text": json.dumps(commands)})


def finish(cid, wait=40):
    until(lambda: not chat(cid)["running"], wait)
    return chat(cid)


def outputs(cid):
    return [m["content"] for m in finish(cid)["messages"] if m["role"] == "tool"]


def requests(cid):
    """What the model was sent in this chat."""
    return [r for r in map(json.loads, inside("cat /tmp/requests.jsonl").splitlines()) if f"/root/chats/{cid}.jsonl" in r[0]["content"]]


def test_shell():
    say("shell", "pkill -f some_name_nobody_has; echo survived", "false | tail -1", "yes | head -1", "exit 3",
        "touch /core/x || mount -o remount,rw /core || umount /core", "head -c 50000 /dev/zero | tr '\\0' a", "cat; echo not blocked")
    o = outputs("shell")
    check("pkill -f does not kill its own shell", "survived" in o[0], o[0])
    check("a failure inside a pipe is shown", "1 | 0" in o[1], o[1])
    check("a pipe cut by head is not called a failure", o[2].endswith("[exit code 0]"), o[2])
    check("exit codes are passed on", "[exit code 3]" in o[3], o[3])
    check("the core cannot be changed", "[exit code 0]" not in o[4], o[4])
    check("long output is cut", len(o[5]) < 21_000 and "middle cut" in o[5], len(o[5]))
    check("a command that reads input does not hang", "not blocked" in o[6], o[6])


def test_pictures():
    say("pics", "printf '\\211PNG\\r\\n\\032\\nrest' > /tmp/p.png; mkdir -p /root/plugins/eye; cd /root/plugins/eye; "
        "printf '#!/bin/sh\\n[ $CHAT_ID = pics ] || exit 0\\necho \\047{\"role\":\"system\",\"content\":\"picture\",\"images\":[\"/tmp/p.png\",\"/tmp/gone.png\"]}\\047 >> $CHAT_FILE\\nrm after\\n' > after; chmod +x after")
    data = finish("pics")
    n = next((i for i, m in enumerate(data["messages"]) if m.get("images")), -1)
    sent: dict[str, Any] = next((m for m in requests("pics")[-1] if "<system-message>\npicture\n" in m["content"]), {})
    check("a plugin can show the model a picture", sent.get("images") == ["iVBORw0KGgpyZXN0"], sent)
    check("a missing picture is explained", "[picture not shown: /tmp/gone.png]\n</system-message>" in sent.get("content", ""), sent)
    check("the page can show the picture", web(f"/api/chats/pics/pictures/{n}/0")[0] == 200)
    check("the page cannot get other files", web("/api/chats/pics/pictures/0/0")[0] == 404)


def test_look():
    say("look", "printf '\\211PNG\\r\\n\\032\\nrest' > /tmp/q.png; cd /tmp; look q.png; echo after", ["sleep 2; look /tmp/q.png", 0],
        "look /tmp/none.png", "echo text > /tmp/t.png; look /tmp/t.png", "MODEL=blind look /tmp/q.png", "look")
    data, picture = finish("look"), "iVBORw0KGgpyZXN0"
    tools = [m for m in data["messages"] if m["role"] == "tool"]
    check("look puts the picture with the command that ran it", tools[0].get("images") == ["/tmp/q.png"] and tools[0]["content"].startswith("after"), tools[0])
    sent = requests("look")
    text = "<system-message>\nWhat you looked at: /tmp/q.png\n</system-message>"
    check("the model gets it in a user message after the result", [m["role"] for m in sent[1][-2:]] == ["tool", "user"] and "images" not in sent[1][-2] and sent[1][-1]["content"].startswith(text) and sent[1][-1].get("images") == [picture], sent[1][-2:])
    say("look3", {"together": ["look /tmp/q.png", "echo between"]})
    finish("look3")
    both = requests("look3")[1]
    check("and after all the results of that step", [m["role"] for m in both[-4:]] == ["assistant", "tool", "tool", "user"] and both[-1].get("images") == [picture], both[-4:])
    said = [m["content"] for m in tools[2:]]
    check("look says why it cannot show something", all(w in s and "exit code 1" in s for w, s in zip(("not a file", "not a PNG", "blind, cannot see", "Use: look"), said, strict=True)) and not any(m.get("images") for m in tools[1:]), said)
    check("a command in the background shows its picture when it ends", until(lambda: any(m["role"] == "system" and m.get("images") == ["/tmp/q.png"] for m in chat("look")["messages"])), chat("look")["messages"][-3:])
    say("look2", "printf '#!/bin/sh\\necho mine\\n' > /root/tools/look; chmod +x /root/tools/look; look x; rm /root/tools/look")
    check("the agent can replace look", outputs("look2")[0].startswith("mine"), outputs("look2"))


def test_why():
    say("why", ["echo one", None, "Say one"], ["echo two", 5, 7], "echo three")
    data = finish("why")
    said = [m["tool_calls"][0]["function"]["arguments"].get("why") for m in data["messages"] if m.get("tool_calls")]
    check("the reason for a command is kept in the chat", said == ["Say one", 7, None], said)
    check("and changes nothing about how it runs", outputs("why") == [f"{n}\n\n[exit code 0]" for n in ("one", "two", "three")], outputs("why"))


def test_long():
    say("long", "sleep 30 & echo ok")
    said = outputs("long")
    check("a background program does not block", said == ["ok\n\n[exit code 0]"], said)


def test_background():
    say("bg", ["echo begun; sleep 3; echo ended; false | true", 1], "echo meanwhile")
    first = outputs("bg")
    check("a long command goes on in the background", "begun" in first[0] and "still running, pid" in first[0] and "meanwhile" in first[1], first)
    check("the agent is woken when it ends", until(lambda: [m["role"] for m in chat("bg")["messages"]][-2:] == ["system", "assistant"]), chat("bg")["messages"])
    note = finish("bg")["messages"][-2]["content"]
    check("and told how it ended", "exit code 0, but parts of the pipe ended with 1 | 0" in note and "ended" in note and "begun" in note, note)

    say("zero", {"together": [["sleep 3333", 0], "echo next"]}, "pkill -xf 'sleep 3333'")
    o = outputs("zero")
    check("wait 0 does not hold up the next command", "still running" in o[0] and "next" in o[1], o)
    say("order", {"together": [["sleep 3; echo x > /tmp/first", 1], "touch /tmp/second"]})
    o = outputs("order")
    check("a command does not run while the one before it is unexpectedly still going", "not run" in o[1] and "No such file" in inside("ls /tmp/second"), o)

    began = time.time()
    say("default", "sleep 30")
    finish("default")
    check("the default wait is 10 seconds", 9 < time.time() - began < 14, time.time() - began)
    web("/api/chats/default/stop", {})

    say("halt", ["sleep 7", 0], ["sleep 60", 600])
    until(lambda: inside("pgrep -xf 'sleep 60'").strip())
    web("/api/chats/halt/stop", {})
    until(lambda: any("ended" in m["content"] for m in chat("halt")["messages"] if m["role"] == "system"))
    m = finish("halt")["messages"]
    check("a stopped chat is told but not woken", m[-2]["role"] == "system" and m[-1]["content"] == "[stopped by the user]", m)
    check("no leftovers from finished commands", not [f for f in inside("cd /root/output; for j in *.job; do cat $j; done").splitlines() if "sleep 7" in f])


def test_hooks():
    say("hooks", "mkdir -p /root/plugins/a /root/plugins/b; cd /root/plugins; echo 'Always say moo.' > a/prompt.md; "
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
    inside("rm -r /root/plugins/b")


def test_edit():
    say("edit", "mkdir -p /root/plugins/c; cd /root/plugins/c; printf '#!/bin/sh\\n[ $CHAT_ID = edit ] && sed -i s/walrus/pelican/ $CHAT_FILE; true\\n' > before; "
        "chmod +x before; echo walrus; echo 'not json' >> /root/chats/edit.jsonl")
    data = finish("edit")
    check("a plugin can edit the chat before the model reads it", "pelican" in requests("edit")[-1][-1]["content"], requests("edit")[-1][-2:])
    check("a broken line in the chat is skipped", data["messages"][-1]["content"] == "done", data)


def test_services():
    inside('''cd /root/startup
printf '#!/bin/sh\\nexec sleep 1111\\n' > s; printf '#!/bin/sh\\necho x >> /tmp/once\\n' > once; printf '#!/bin/sh\\necho why; exit 5\\n' > bad
chmod +x s once bad; echo x > forgot''')
    pid = until(lambda: inside("pgrep -xf 'sleep 1111'").strip())
    check("a startup program runs", pid)
    check("a failing one is tried again and reported", until(lambda: "ended 2 times, last with exit code 5: why" in chat("none")["problems"].get("startup/bad", "")), chat("none")["problems"])
    check("one that is not executable is reported", until(lambda: "Permission denied" in chat("none")["problems"].get("startup/forgot", "")), chat("none")["problems"])
    inside(f"kill {pid}")
    new = until(lambda: (p := inside("pgrep -xf 'sleep 1111'").strip()) and p != pid and p)
    check("it is run again when it dies", new)
    inside("sed -i s/1111/2222/ /root/startup/s")
    check("it is run again when it changes", until(lambda: inside("pgrep -xf 'sleep 2222'").strip() and not inside("pgrep -xf 'sleep 1111'").strip()))
    check("one that ends well is not repeated", inside("cat /tmp/once").split() == ["x"], inside("cat /tmp/once"))
    inside("rm /root/startup/bad /root/startup/forgot")


def test_tools():
    say("tools", "cd /root/tools; printf '#!/bin/sh\\n# Says hi. Use: greet NAME\\necho hi $1\\n' > greet; chmod +x greet; "
        "printf '#!/usr/bin/python3\\n\"\"\"\\nAdds. Use: add 1 2\\n\"\"\"\\nimport os\\n' > add; printf 'import os\\n' > bare; chmod +x bare; head -c 5000 /dev/urandom > junk; "
        "(printf '# '; head -c 9000 /dev/zero | tr '\\0' z) > long", "greet Larry")
    o, system = outputs("tools"), requests("tools")[-1][0]["content"]
    check("a tool runs by its name", o[1].startswith("hi Larry"), o[1])
    check("tools are described in every chat", "- greet: Says hi. Use: greet NAME\n" in system and "- add: Adds. Use: add 1 2 (cannot run" in system, system[-1500:])
    check("a tool without a comment is pointed out", "- bare: (no description" in system and "- junk: " in system)
    check("a long description is cut", "z" * 290 in system and "z" * 310 not in system)
    inside("cd /root/tools; rm add bare junk long")


def test_refused():
    say("refused", "mkdir -p /root/plugins/big; cd /root/plugins/big; printf '#!/bin/sh\\n[ $CHAT_ID = refused ] && echo TOO-\"\"BIG; true\\n' > before; chmod +x before",
        "rm -r /root/plugins/big", "true")
    data = finish("refused")
    last = [r[-1]["content"] for r in requests("refused")]
    check("the loop survives a plugin the model refuses", data["messages"][-1]["content"] == "done" and not data["error"], data["error"])
    check("the agent is told why", any("left out of this step" in t and "prompt too long" in t for t in last), last)
    check("the problem goes away once repaired", "the last step" not in data["problems"], data["problems"])
    say("refused2", "echo a long enough start that the title of this chat does not have it", "echo TOO-BIG")
    check("a chat that is itself too big shows the error", "prompt too long" in (finish("refused2")["error"] or ""))


def test_views():
    check("a new agent has made nothing", not blank, blank)
    inside('''cd /root/views; mkdir "To do" live wrong empty Chat; echo x > Chat/index.html; echo '<p>hello' > "To do/index.html"; echo '{"a": 1}' > "To do/items.json"
echo http://localhost:4151 > live/url; echo 'javascript:alert(1)' > wrong/url; echo secret > /root/views/secret.json''')
    def listed():
        return json.loads(web("/api/views")[1])
    found = {v["name"]: v for v in listed()["views"] if not v["own"]}
    check("views are listed", found["To do"]["url"] is None and found["live"]["url"] == "http://localhost:4151", found)
    check("broken views are reported", found["wrong"]["problem"] and found["empty"]["problem"] and found["Chat"]["problem"], found)
    path = "/To%20do/"
    check("a view is served on its own port", "hello" in web(path, port=VIEWS)[1] and "const novum" in web("/novum.js", port=VIEWS)[1] and web("/views" + path)[0] == 404)
    check("a view's data can be read", json.loads(web(path + "items.json", port=VIEWS)[1]) == {"a": 1})
    check("and saved", web(path + "items.json", ["é"], port=VIEWS)[0] == 200 and inside("cat '/root/views/To do/items.json'").split() == ["[", '"é"', "]"], inside("ls -la '/root/views/To do'"))
    check("only data files can be saved", all(web(p, "x", port=VIEWS)[0] in (400, 404) for p in (path + "index.html", path + "..%2fx.json", "/../x.json", "/nope/x.json")) and inside("cat '/root/views/To do/index.html'; ls /root/x.json /root/views/x.json").count("No such") == 2 and "hello" in inside("cat '/root/views/To do/index.html'"))
    check("files outside a view are not served", all(web(p, port=VIEWS)[0] == 404 for p in (path + "..%2fsecret.json", "/../steps.jsonl", "/%2e%2e/steps.jsonl", "/secret.json", "/", "/api/nothing")))
    check("a view can use the chats", web("/api/chats", port=VIEWS)[0] == 200)
    check("the core's own views are on the page's port", "novum.chat(" in web("/Chat/")[1] and "novum.chats(" in web("/History/")[1] and web("/Chat/../../core.py")[0] == 404 and web(path)[0] == 404)
    def was():
        return next(v["changed"] for v in listed()["views"] if v["name"] == "To do")
    before = was()
    inside("echo 1 > '/root/views/To do/other.json'")
    check("new data does not load a view again", was() == before)
    inside("mkdir '/root/views/To do/js'; echo 1 > '/root/views/To do/js/a.js'")
    check("a changed file does", was() != before)
    check("other websites cannot post", web("/api/chats/evil", {"text": "x"}, "text/plain")[0] == 400 and web(path + "items.json", "x", "text/plain", VIEWS)[0] == 400)


def run(path, args, kind="application/json"):
    """Run a program the way a view does. Gives the status, and each line of the answer."""
    status, text = web(path, args, kind, VIEWS)
    return status, [json.loads(line) for line in text.splitlines()]


def test_programs():
    inside("""mkdir -p /root/views/P/bin /root/views/P/.hid; cd /root/views/P; echo hi > index.html
printf '#!/bin/sh\\nprintf "%%s|" "$@"; pwd; echo oops >&2' > show
printf '#!/bin/sh\\necho partly; exit 3' > bin/fail
printf '#!/usr/bin/env python3\\nimport time\\nfor i in range(3): print(i); time.sleep(.5)' > slow
printf '#!/bin/sh\\nsleep 1717 & echo started' > leaves
printf '#!/bin/sh\\necho on; exec sleep 1818' > forever
printf 'no first line' > strange; printf '#!/no/such\\n' > nothing
printf '#!/bin/sh\\necho from a tool' > /root/tools/viewtool; echo '#!/bin/sh' > plain; echo secret > /root/outside
chmod +x show bin/fail slow leaves forever strange nothing /root/tools/viewtool; cp show .hid/show; cp show .dot
ln -s /usr/bin/id link; ln -s /usr/bin dirlink; ln -s /usr/bin /root/views/L; ln -s /root/tools/viewtool toollink""")
    code, lines = run("/P/show", ["a b", "$(id)", "; ls", "*", ""])
    out = "".join(line.get("out", "") for line in lines)
    check("a view's program runs in its folder, with its arguments as they are", code == 200 and out == "a b|$(id)|; ls|*||/root/views/P\n", lines)
    check("errors are kept apart, and the exit code comes last", {"err": "oops\n"} in lines and lines[-1] == {"code": 0}, lines)
    check("a failure gives the output and the exit code", run("/P/bin/fail", [])[1] == [{"out": "partly\n"}, {"code": 3}])
    check("tools can be run too, also by a link", all(run(p, [])[1][0] == {"out": "from a tool\n"} for p in ("/P/viewtool", "/P/toollink")))
    check("a program that cannot start is a failure", all(run(p, [])[1][-1]["code"] not in (0, None) for p in ("/P/strange", "/P/nothing")), run("/P/strange", []))
    no = ["/P/link", "/P/dirlink/id", "/L/id", "/P/..%2f..%2f..%2fusr%2fbin%2fid", "/P/%2fusr%2fbin%2fid", "/P/plain", "/P/index.html", "/P/.dot", "/P/.hid/show", "/P/bin", "/P/none", "/P/bin/../../../../usr/bin/id"]
    check("nothing else can be run", all(run(p, [])[0] == 404 for p in no), [(p, run(p, [])) for p in no])
    check("arguments must be a list of texts", all(run("/P/show", a)[0] == 400 for a in ("a b", {"a": 1}, [1], [["a"]], ["a\0b"])))
    check("other websites cannot run programs", run("/P/show", [], "text/plain")[0] == 400)
    check("and not on the page's port", web("/P/show", [])[0] == 400 and web("/api/P/show", [], port=VIEWS)[0] == 400)
    req, began, times = urllib.request.Request(f"http://127.0.0.1:{VIEWS}/P/slow", b"[]", {"Content-Type": "application/json"}), time.time(), []
    with urllib.request.urlopen(req, timeout=10) as r:
        for _ in r:
            times.append(time.time() - began)
    check("lines come while it runs", len(times) == 4 and times[0] < 0.5 and times[2] > 0.9, times)
    began = time.time()
    check("something it leaves running does not hold it up", run("/P/leaves", [])[1] == [{"out": "started\n"}, {"code": 0}] and time.time() - began < 3 and inside("pgrep -xf 'sleep 1717'").strip())
    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{VIEWS}/P/forever", b"[]", {"Content-Type": "application/json"}), timeout=10) as r:
        r.readline()
        going = inside("pgrep -xf 'sleep 1818'").strip()
    check("a program stops when its view goes away", going and until(lambda: not inside("pgrep -xf 'sleep 1818'").strip(), 5), going)
    def was():
        return next(v["changed"] for v in json.loads(web("/api/views")[1])["views"] if v["name"] == "P")
    before = was()
    inside("cd /root/views/P; echo x > chart.png; echo x > cache.db; echo x > notes.txt")
    check("a file that a program writes does not load the view again", was() == before)
    inside("echo '# new' >> /root/views/P/show")
    check("a changed program does", was() != before)


def test_layout():
    def now():
        return json.loads(web("/api/views")[1])
    first = now()
    names = [p["tabs"] for p in first["layout"]["docked"]["row"]]
    check("the first layout has the history and the chat", names == [["History"], ["Chat"]] and "History" in inside("cat /root/layout.json"), first)
    place = {"docked": {"tabs": ["Chat"]}, "windows": [{"tabs": ["History"], "left": 10}], "closed": []}
    check("the page can save a layout", web("/api/layout", {"layout": place, "version": first["version"]})[0] == 200 and now()["layout"] == place, now())
    check("but not over a change it has not seen", web("/api/layout", {"layout": place, "version": "1"})[0] == 409)
    inside("""echo '{"docked": {"row": [5, {"tabs": "Chat"}, {"tabs": ["Chat"], "size": "big", "mine": 1}]}, "mine": 2}' > /root/layout.json""")
    check("a strange layout is left to the page", now()["layout"]["mine"] == 2 and not now()["problem"], now())
    unusable = ["[]", "{}", '{"docked": NaN}', '{"docked":' + "[" * 100000, '{"docked":']
    check("one that cannot be used is reported", all(inside(f"cat > /root/layout.json <<'X'\n{u}\nX") == "" and now()["layout"] is None and now()["problem"] for u in unusable))
    inside("echo 'body { color: red }' > /root/style.css")
    check("the page gets the agent's style", now()["style"] and "red" in web("/style.css")[1])
    check("a broken layout file is reported", now()["layout"] is None and "cannot be read" in now()["problem"], now())
    say("layout", "true")
    finish("layout")
    check("and the agent is told", "layout.json" in requests("layout")[-1][-1]["content"], requests("layout")[-1][-1])
    check("reset works on a broken file", web("/api/layout/reset", {})[0] == 200 and [p["tabs"] for p in now()["layout"]["docked"]["row"]] == names and not now()["problem"], now())
    check("and turns the style off", now()["style"] is None and web("/style.css")[0] == 404)
    check("both are kept", "docked" in inside("cat /root/layout.old.json") and "red" in inside("cat /root/style.old.css"))
    say("layout", "true")
    finish("layout")
    told = inside("grep -c 'pressed Reset' /tmp/requests.jsonl").strip()      # in whichever chat had the next step
    check("the agent is told about the reset, once", told == "1", told)
    inside("echo 'body { color: blue }' > /root/style.css")
    web("/api/layout/reset", {})
    check("a reset can be undone", web("/api/layout/undo", {})[0] == 200 and "blue" in web("/style.css")[1] and web("/api/layout/undo", {})[0] == 409)
    check("other websites cannot reset", web("/api/layout/reset", {}, "text/plain")[0] == 400)


def test_status():
    say("status", "sleep 1234 & true", "sleep 6")
    finish("status")
    say("status", "true")
    finish("status")
    last = requests("status")[-1][-1]["content"]
    check("status shows programs left running", "sleep 1234" in last, last)
    check("status shows how full the chat is", "110 of 1,000 tokens" in last, last)


def test_waiting():
    say("wait", ["sleep 6; echo slept", 600])
    until(lambda: chat("wait")["messages"])
    web("/api/chats/wait", {"text": "one more thing"})
    check("a message sent during work is shown as waiting", [m["content"] for m in chat("wait")["waiting"]] == ["one more thing"])
    began = time.time()
    data = finish("wait")
    check("and is read at once, while the command goes on", time.time() - began < 3 and "the user sent a message" in data["messages"][2]["content"] and [m["role"] for m in data["messages"]] == ["user", "assistant", "tool", "user", "assistant"] and not data["waiting"], data["messages"])
    check("and the command still finishes", until(lambda: any(m["role"] == "system" and "slept" in m["content"].split("The end of it:")[-1] for m in chat("wait")["messages"])), chat("wait")["messages"])


def test_side():
    say("trunk", "echo one", ["sleep 6; echo slow", 600])
    until(lambda: len(chat("trunk")["messages"]) == 4)      # the second command runs now
    before = chat("trunk")["messages"]
    web("/api/chats/trunk_side_1", {"text": '["echo aside"]', "from": "trunk"})
    side = finish("trunk_side_1")["messages"]
    check("a side chat starts as a copy of the other chat", side[:4] == before, side)
    check("a command that still runs there is closed here", side[4]["role"] == "tool" and "runs in the other chat" in side[4]["content"], side[4])
    check("a message marks where the side chat starts", side[5]["role"] == "system" and side[5].get("side") == "trunk" and "/root/chats/trunk.jsonl" in side[5]["content"], side[5])
    check("and it answers what was asked there", [m["role"] for m in side[6:]] == ["user", "assistant", "tool", "assistant"] and side[8]["content"].startswith("aside") and side[9]["content"] == "done", side[6:])
    web("/api/chats/trunk_side_1", {"text": "and one more", "from": "trunk"})
    more = finish("trunk_side_1")["messages"]
    check("the next message does not copy again", len(more) == len(side) + 2 and sum("side" in m for m in more) == 1, more)
    trunk = finish("trunk")["messages"]
    check("the other chat goes on by itself", trunk[:4] == before and [m["role"] for m in trunk[4:]] == ["tool", "assistant"] and "aside" not in json.dumps(trunk), trunk)
    for source in ("nothing", "../trunk", 7):
        web("/api/chats/alone_side_1", {"text": "hello", "from": source})
    alone = finish("alone_side_1")["messages"]
    check("a chat that is not there is not copied", [m["content"] for m in alone if m["role"] != "assistant"] == ["hello"] * 3, alone)


def test_help():
    """Every page the system message sends the agent to exists, and its example works as it is."""
    names = re.findall(r"^/root/(\w+)", open("core/prompt.md").read(), re.M)
    pages = {n: inside(f"cat /core/help/{n}.md") for n in names}
    examples = {n: re.findall(r"```bash\n(.*?)```", text, re.S) for n, text in pages.items()}
    check("each thing in the system message has a help page with one example", len(names) == 7 and all(len(e) == 1 for e in examples.values()), {n: len(e) for n, e in examples.items()})
    say("help", "true")
    finish("help")
    said = {n: inside("PATH=/root/tools:$PATH\n" + e[0].replace("/root/chats/ID.jsonl", "/root/chats/help.jsonl")) for n, e in examples.items()}
    check("the tool example works", "/root/" in said["tools"], said["tools"])
    now = json.loads(web("/api/views")[1])
    check("the view example works", any(v["name"] == "Disk" and not v["problem"] for v in now["views"]) and "out" in run("/Disk/space", [])[1][0] and "novum.run" in web("/Disk/", port=VIEWS)[1], now)
    check("the layout and style examples work", now["layout"] and now["layout"]["windows"][0]["tabs"] == ["Clock"] and now["style"] and not now["problem"], now)
    check("the startup example works", until(lambda: "free" in inside("cat /root/disk.jsonl"), 60), inside("cat /root/startup/disk-log.log"))
    say("help", "true")
    finish("help")
    last = requests("help")[-1]
    check("the plugin example works", "This chat uses 110 of 1000 tokens." in last[-1]["content"], last[-1])
    check("the example that shortens a chat works", "What happened before, in short" in last[1]["content"] and "done" in inside("cat /root/chats/help.jsonl.full"), last)
    check("the tool is shown in the next chat", "- biggest: biggest FOLDER: the ten largest files" in last[0]["content"], last[0]["content"][-400:])


def test_system_messages():
    """Many models take only one system message, at the top."""
    sent = [json.loads(r) for r in inside("cat /tmp/requests.jsonl").splitlines()]
    wrong = [r for r in sent if [i for i, m in enumerate(r) if m["role"] == "system"] != [0]]
    check("the model gets one system message, at the top", sent and not wrong, wrong[:1])
    woken: list[dict[str, Any]] = next((r for r in requests("bg") if "ended: exit code" in r[-1]["content"]), [{}, {}])
    check("a message from the core after an answer is a user message in tags", [m.get("role") for m in woken[-2:]] == ["assistant", "user"] and woken[-1]["content"].startswith("<system-message>\nThe command with pid"), woken[-2:])
    last = requests("hooks")[-1][-1]
    check("what before prints is added to the message before it, in tags", last["role"] == "tool" and last["content"].startswith("two\n\n[exit code 0]\n\n<system-message>\n") and last["content"].endswith("\n</system-message>"), last)
    check("and is not saved in the chat", "<system-message>" not in inside("cat /root/chats/hooks.jsonl /root/chats/bg.jsonl"))


def test_restart():
    say("stopped", ["sleep 63", 600])
    say("cut", ["sleep 61", 600], "echo after restart")
    say("behind", ["sleep 62", 0])
    finish("behind")
    until(lambda: inside("pgrep -xf 'sleep 63'").strip() and inside("pgrep -xf 'sleep 61'").strip())
    web("/api/chats/stopped/stop", {})
    check("stop stops the command", until(lambda: not chat("stopped")["running"], 5) and not inside("pgrep -xf 'sleep 63'").strip())
    inside("""echo '{"role": "user", "content": "sent before the restart"}' > /root/chats/cut.waiting""")
    inside("pkill -f core/core.py")
    time.sleep(1)
    until(lambda: web("/api/chats")[0] == 200)
    data = finish("cut")
    said = [m.get("content") for m in data["messages"]]
    check("work goes on after a restart", any("after restart" in s and "exit code" in s for s in said) and any("this command was interrupted" in s for s in said), said)
    check("a waiting message survives a restart", "sent before the restart" in said, said)
    check("the agent is told that a restart interrupted a background command", any("was interrupted. It may still be running. It was: sleep 62" in m["content"] for m in finish("behind")["messages"]), chat("behind"))
    check("a stopped chat stays stopped", chat("stopped")["messages"][-1]["content"] == "[stopped by the user]" and not chat("stopped")["running"])
    check("one copy of each startup program runs after a restart", until(lambda: len(inside("pgrep -xf 'sleep 2222'").split()) == 1), inside("pgrep -af 'sleep 2222'"))


if __name__ == "__main__":
    rules = subprocess.run(["uv", "run", "-q", "check.py"], capture_output=True, text=True)
    check("the code keeps the rules in AGENTS.md", rules.returncode == 0, rules.stdout + rules.stderr)
    try:
        compose("up", "-d", "--build")
        subprocess.run(["docker", "exec", "-i", NAME, "sh", "-c", "cat > /tmp/fake.py"], input=FAKE, text=True, check=True)
        subprocess.run(["docker", "exec", "-d", NAME, "python3", "/tmp/fake.py"], check=True)
        assert until(lambda: web("/api/chats")[0] == 200), "the core did not start"
        until(lambda: "fake" in inside("curl -s -d '{}' http://127.0.0.1:9999/api/show"))
        blank = inside("cd /root; ls -A tools views startup plugins | grep -v :$").strip()
        subprocess.run(["docker", "cp", "-q", "examples/.", f"{NAME}:/root/plugins/"], check=True)
        with ThreadPoolExecutor() as pool:
            runs = [(t, pool.submit(t)) for t in (test_shell, test_pictures, test_look, test_why, test_long, test_background, test_hooks, test_edit, test_services, test_tools, test_refused, test_views, test_programs, test_layout, test_status, test_waiting, test_side)]
        for t, r in [*runs, (test_help, None), (test_system_messages, None), (test_restart, None)]:
            try:
                r.result() if r else t()
            except Exception as e:
                check(t.__name__, False, repr(e))
    finally:
        if "keep" not in sys.argv:
            compose("down", "-v")
    print(f"\n{len(failed)} failed" if failed else "\nall passed")
    sys.exit(bool(failed))
