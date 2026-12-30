"""Tests the core in throwaway containers, with a fake model that runs the commands it is sent. Each group of tests has a novum of its own,
and all groups run at the same time.

  ./dev test                    all of it
  ./dev test models recovery    only these groups. They are at the end of this file
  ./dev test keep ...           leave the containers running
"""
import json
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fakes import CLAUDE, COPIES, FAKE
from harness import (
    GROUP,
    GROUPS,
    IMAGE,
    NAME,
    PORT,
    VIEWS,
    blank,
    chat,
    check,
    compose,
    failed,
    finish,
    inside,
    outputs,
    problems,
    requests,
    say,
    until,
    web,
)
from test_providers import test_connect, test_providers
from test_secrets import (
    test_any_text,
    test_carried,
    test_fake_tokens,
    test_hosts,
    test_no_leak,
    test_rebuilt,
    test_renewed,
    test_saved,
    test_secrets_page,
    test_sign_in,
    test_silent_secrets,
    test_window,
)
from test_setup import test_setup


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


def test_pictures():
    say("pics", "printf '\\211PNG\\r\\n\\032\\nrest' > /tmp/p.png; mkdir -p /home/agent/apps/Chat/data/plugins/eye; cd /home/agent/apps/Chat/data/plugins/eye; "
        "printf '#!/bin/sh\\n[ $CHAT_ID = pics ] || exit 0\\necho \\047{\"role\":\"system\",\"content\":\"picture\",\"images\":[\"/tmp/p.png\",\"/tmp/gone.png\"]}\\047 >> $CHAT_FILE\\nrm after\\n' > after; chmod +x after")
    data = finish("pics")
    n = next((i for i, m in enumerate(data["messages"]) if m.get("images")), -1)
    sent: dict[str, Any] = next((m for m in requests("pics")[-1] if "<system-message>\npicture\n" in m["content"]), {})
    check("a plugin can show the model a picture", sent.get("images") == ["iVBORw0KGgpyZXN0"], sent)
    check("a missing picture is explained", "[picture not shown, it is gone, or too long ago: /tmp/gone.png]\n</system-message>" in sent.get("content", ""), sent)
    check("the page can show the picture", web(f"/apps/Chat/api/chats/pics/pictures/{n}/0")[0] == 200)
    check("the page cannot get other files", web("/apps/Chat/api/chats/pics/pictures/0/0")[0] == 404)


def test_look():
    say("look", "printf '\\211PNG\\r\\n\\032\\nrest' > /tmp/q.png; cd /tmp; look q.png; echo after", ["sleep 2; look /tmp/q.png", 0],
        "look /tmp/none.png", "echo text > /tmp/t.png; look /tmp/t.png", "look")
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
    check("look says why it cannot show something", all(w in s and "exit code 1" in s for w, s in zip(("not a file", "not a PNG", "Use: look"), said, strict=True)) and not any(m.get("images") for m in tools[1:]), said)
    check("a command in the background shows its picture when it ends", until(lambda: any(m["role"] == "system" and m.get("images") == ["/tmp/q.png"] for m in chat("look")["messages"])), chat("look")["messages"][-3:])
    say("look2", "printf '#!/bin/sh\\necho mine\\n' > /home/agent/tools/look; chmod +x /home/agent/tools/look; look x; rm /home/agent/tools/look", "look x")
    said = outputs("look2")
    check("the agent can have its own look, and go back to the built-in one", said[0].startswith("mine") and "is not a file" in said[1], said)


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
    say("bg", ["echo begun; sleep 5; echo ended; false | true", 1], "echo meanwhile")
    first = outputs("bg")
    check("a long command goes on in the background", "begun" in first[0] and "still running, pid" in first[0] and "meanwhile" in first[1], first)
    check("the agent is woken when it ends", until(lambda: [m["role"] for m in chat("bg")["messages"]][-2:] == ["system", "assistant"]), chat("bg")["messages"])
    note = finish("bg")["messages"][-2]["content"]
    check("and told how it ended", "exit code 0, but parts of the pipe ended with 1 | 0" in note and "ended" in note and "begun" in note, note)


def test_order():
    say("zero", {"together": [["sleep 3333", 0], "echo next"]}, "pkill -xf 'sleep 3333'")
    o = outputs("zero")
    check("wait 0 does not hold up the next command", "still running" in o[0] and "next" in o[1], o)
    say("order", {"together": [["sleep 3; echo x > /tmp/first", 1], "touch /tmp/second"]})
    o = outputs("order")
    check("a command does not run while the one before it is unexpectedly still going", "not run" in o[1] and "No such file" in inside("ls /tmp/second"), o)


def test_default_wait():
    say("default", "sleep 30")
    until(lambda: len(chat("default")["messages"]) == 2)        # it is asked to run now
    began = time.time()
    until(lambda: len(chat("default")["messages"]) > 2)
    took = time.time() - began
    check("the default wait is 10 seconds", 9 < took < 14, took)
    web("/apps/Chat/api/chats/default/stop", {})


def test_halt():
    say("halt", ["until [ -e /tmp/go ]; do sleep 0.1; done", 0], ["sleep 60", 600])
    until(lambda: inside("pgrep -xf 'sleep 60'").strip())
    web("/apps/Chat/api/chats/halt/stop", {})
    until(lambda: not chat("halt")["running"])
    inside("touch /tmp/go")
    until(lambda: any("ended" in m["content"] for m in chat("halt")["messages"] if m["role"] == "system"))
    m = finish("halt")["messages"]
    check("a stopped chat is told but not woken", m[-2]["role"] == "system" and m[-1]["content"] == "[stopped by the user]", m)
    say("haltroot", ["echo begun; sudo sleep 64", 600])
    until(lambda: inside("pgrep -xf 'sleep 64'").strip())
    web("/apps/Chat/api/chats/haltroot/stop", {})
    check("stop also ends what runs with sudo", until(lambda: not chat("haltroot")["running"], 5) and not inside("pgrep -xf 'sleep 64'").strip())
    check("no leftovers from finished commands", not [f for f in inside("cat /home/agent/apps/Chat/data/background/*").splitlines() if "/tmp/go" in f])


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


def test_edit():
    say("edit", "mkdir -p /home/agent/apps/Chat/data/plugins/c; cd /home/agent/apps/Chat/data/plugins/c; printf '#!/bin/sh\\n[ $CHAT_ID = edit ] && sed -i s/walrus/pelican/ $CHAT_FILE; true\\n' > before; "
        "chmod +x before; echo walrus; echo 'not json' >> /home/agent/apps/Chat/data/chats/edit.jsonl")
    data = finish("edit")
    check("a plugin can edit the chat before the model reads it", "pelican" in requests("edit")[-1][-1]["content"], requests("edit")[-1][-2:])
    check("a broken line in the chat is skipped", data["messages"][-1]["content"] == "done", data)


def test_log():
    """The command log, of an app, one of its programs and the agent."""
    inside(r"""mkdir -p /home/agent/apps/Told/views; cd /home/agent/apps/Told; echo hi > views/main.html
printf '#!/bin/sh\nlog from a view\nlog --problem of a view\n' > say; printf '#!/bin/sh\necho begun\nlog all is well; log --problem the key was rejected > first; log --problem the key was rejected > again; log --problem "no\nroom" > second; exec sleep 7777\n' > start; chmod +x say start""")
    until(lambda: inside("cat /home/agent/apps/Told/second").strip().isdigit())
    first, again, second = inside("cd /home/agent/apps/Told; cat first again second").split()
    def mine():
        return [(str(p["id"]), p["problem"]) for p in json.loads(inside("cat /run/novum/problems.json")) if p["in"] == "apps/Told"]
    check("an app reports a problem, which keeps its id while it is open", first == again != second and mine() == [(first, "the key was rejected"), (second, "no\nroom")], (first, again, second, mine()))
    check("it is in the log of the app, with what it logs and prints", log("Told") == f"[starting]\nbegun\nall is well\nPROBLEM {first} in apps/Told: the key was rejected\nPROBLEM {second} in apps/Told: no\n    room\n", log("Told"))
    say("told", f"log --fixed {second}; log --fixed {second}; log", "log by hand; log --problem hands; tail -n 1 /run/novum/logs/agent.log")
    o = outputs("told")
    check("the agent is told, and can close it", any(f"Problem {first} in apps/Told: the key was rejected" in r[-1]["content"] for r in requests("told")) and mine() == [(first, "the key was rejected")], (o, mine()))
    check("the command says what is wrong with how it is used", f"There is no open problem {second}." in o[0] and "Use: log TEXT" in o[0], o[0])
    check("what the agent logs itself is in agent.log", " by hand\n" in inside("cat /run/novum/logs/agent.log") and problems().get("agent") == "hands", (o[1], problems()))
    inside(f"/core/tools/log --fixed {o[1].split()[0]}")
    ran = web("/apps/Told/say", [], port=VIEWS)[1]
    check("a program that a view runs is of its app", "from a view" in log("Told") and mine()[-1][1] == "of a view", (ran, mine()))
    inside("cd /home/agent/apps/Told; printf '#!/bin/sh\necho once more; exec sleep 7777\n' > start")
    check("what it reported is cleared when it starts again, and its log goes on", until(lambda: not mine() and log("Told").endswith("[starting]\nonce more\n")) and "begun" in log("Told"), (mine(), log("Told")))
    inside("rm -r /home/agent/apps/Told")


def test_start():
    inside('''mkdir -p /home/agent/apps/s /home/agent/apps/once; cd /home/agent/apps
printf '#!/bin/sh\\nexec sleep 1111\\n' > s/start; printf '#!/bin/sh\\necho x >> /tmp/once\\n' > once/start; chmod +x s/start once/start''')
    pid = until(lambda: inside("pgrep -xf 'sleep 1111'").strip())
    check("the start program of an app runs", pid)
    inside(f"kill {pid}")
    new = until(lambda: (p := inside("pgrep -xf 'sleep 1111'").strip()) and p != pid and p)
    check("it is run again when it dies", new)
    inside("sed -i s/1111/2222/ /home/agent/apps/s/start")
    check("it is run again when it changes", until(lambda: inside("pgrep -xf 'sleep 2222'").strip() and not inside("pgrep -xf 'sleep 1111'").strip()))
    check("one that ends well is not repeated", inside("cat /tmp/once").split() == ["x"], inside("cat /tmp/once"))
    check("an app without views is not a view, and not a problem", not {"s", "once"} & {v["name"] for v in json.loads(web("/api/views")[1])["views"]})


def test_failing_start():
    inside('''mkdir -p /home/agent/apps/bad /home/agent/apps/touched /home/agent/apps/forgot; cd /home/agent/apps
printf '#!/bin/sh\\necho x >> /tmp/$NOVUM_APP; sleep 5432 & echo why; exit 5\\n' | tee bad/start > touched/start; chmod +x bad/start touched/start; echo x > forgot/start''')
    check("a failing one is tried again and reported", until(lambda: "failed 3 times, so it is not started again until it changes, or after `touch`. The last exit code is 5: why" in problems().get("apps/bad/start", "")), problems())
    until(lambda: "failed 3 times" in problems().get("apps/touched/start", ""))
    inside("touch /home/agent/apps/touched/start")
    began = time.time()
    check("one that is not executable is reported", until(lambda: "Permission denied" in problems().get("apps/forgot/start", "")), problems())
    check("until it is touched", until(lambda: inside("wc -l < /tmp/touched").strip() == "6"), inside("cat /tmp/touched"))
    until(lambda: "failed 3 times" in problems().get("apps/touched/start", ""))
    time.sleep(max(0, began + 3 - time.time()))
    check("but only three times", inside("wc -l < /tmp/bad").strip() == "3", inside("cat /tmp/bad"))
    check("and nothing that it started is left", not inside("pgrep -xf 'sleep 5432'").strip())
    inside("rm -r /home/agent/apps/bad /home/agent/apps/touched /home/agent/apps/forgot")
    check("a problem goes away with the app", until(lambda: "apps/bad/start" not in problems()), problems())


APP = r'''#!/usr/bin/env python3
import http.server, json, os, socketserver, time
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/page"):
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(b"<script>top.x = 1</script>"); return
        if self.path == "/slow":
            self.send_response(200); self.end_headers()
            for i in range(3): self.wfile.write(b"part\n"); self.wfile.flush(); time.sleep(.5)
            return
        if self.path == "/forever":
            self.send_response(200); self.end_headers()
            try:
                while True: self.wfile.write(b"x\n"); self.wfile.flush(); time.sleep(.1)
            finally: open("/tmp/gone", "w").write("gone")
        if self.headers["Upgrade"] and self.path == "/socket":
            self.wfile.write(b"HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nX-Key: " + self.headers["Sec-WebSocket-Key"].encode() + b"\r\n\r\nhello ")
            while (got := self.connection.recv(100)) not in (b"", b"bye"): self.wfile.write(got.upper())
            open("/tmp/ended", "a").write(repr(got)); return
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        self.send_response(201); self.send_header("X-Mine", "yes"); self.end_headers()
        self.wfile.write(json.dumps([self.command, self.path, body]).encode())
    do_POST = do_PUT = do_DELETE = do_GET
    def address_string(self): return ""
    def log_message(self, *a): pass
class S(socketserver.ThreadingMixIn, socketserver.UnixStreamServer): daemon_threads = True
S(os.environ["NOVUM_SOCKET"], H).serve_forever()
'''


def call(path, method="GET", body=None, port=PORT, **headers):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/apps/{path}", body, headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read().decode(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, "", e.headers


def upgrade(path, port, origin):
    """Ask for a WebSocket. Gives the connection, and the headers of the answer with what came right behind them."""
    s = socket.create_connection(("127.0.0.1", port), 10)
    s.sendall(f"GET /apps/{path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: keep-alive, Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Key: abc\r\nOrigin: {origin}\r\n\r\n".encode())
    return s, receive(s, b"hello ")


def receive(s, end):
    got = b""
    while not got.endswith(end) and (part := s.recv(1000)):
        got += part
    return got


def novum_log(what):
    """The first line of each problem in novum.log that is about this, and when it was fixed."""
    return [line for line in log("novum").splitlines() if re.match(rf"(PROBLEM|FIXED) \d+ in {re.escape(what)}(:|$)", line)]


def log(name):
    """A log without the times. A line that has none stays as it is, with a mark."""
    return "".join(line[20:] if re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d ", line) else f"NO TIME: {line}" for line in inside(f"cat '/run/novum/logs/{name}.log'").splitlines(True))


def test_logs():
    long = "Long" * 50
    inside(f'''cd /home/agent/apps; mkdir -p Logs novum Logs-install {long}; printf '#!/bin/sh\\nread x < secret || exit 4\\n' > Logs/start
printf '#!/bin/sh\\necho needs of the app\\n' > Logs/install
printf '#!/bin/sh\\necho I am Logs-install; exec sleep 6666\\n' > Logs-install/start
printf '#!/bin/sh\\nseq 300000; echo the end; sleep 4; echo more; exec sleep 6666\\n' > novum/start
chmod +x Logs/* Logs-install/* novum/*''')
    subprocess.run(["docker", "exec", "-i", "-u", "agent", NAME, "sh", "-c", f"cat > /home/agent/apps/{long}/start; chmod +x /home/agent/apps/{long}/start"], input=APP, text=True, check=True)
    check("the log says when something broke", until(lambda: any("failed 3 times" in line and "cannot open secret" in line for line in novum_log("apps/Logs/start"))), novum_log("apps/Logs/start"))
    inside("cd /home/agent/apps/Logs; echo x > secret; touch start")
    check("and when it was repaired", until(lambda: re.fullmatch(r"FIXED \d+ in apps/Logs/start", novum_log("apps/Logs/start")[-1]) and "apps/Logs/start" not in problems()), novum_log("apps/Logs/start"))
    logs = until(lambda: "needs of the app" in (found := inside("cd /run/novum/logs; head -n 2 Logs-install*.log")) and "I am Logs-install" in found)
    check("no two share a log, whatever they are called", logs, inside("cd /run/novum/logs; head -n 1 *"))
    check("an app with a long name has an API too", until(lambda: call(f"{long}/api/x")[0] == 201), problems())
    until(lambda: "more" in log("novum_"))
    said, size = log("novum_"), int(inside("wc -c < /run/novum/logs/novum_.log"))
    check("a long log keeps its newest half, and goes on", 400_000 < size < 1_000_000 and said.endswith("\n299999\n300000\nthe end\nmore\n") and "\0" not in said and "NO TIME" not in said, (size, said[-100:]))
    inside("yes 'not the newest' | head -c 1100000 | sudo tee -a /run/novum/logs/novum.log > /dev/null; mkdir /home/agent/apps/hollow")
    check("so does the log of novum itself", until(lambda: " in apps/hollow: it needs" in (text := inside("cat /run/novum/logs/novum.log")) and len(text) < 600_000), len(inside("cat /run/novum/logs/novum.log")))
    check("novum keeps only these in its folder", inside("ls /run/novum").split() == ["internal", "logs", "problems.json"], inside("ls /run/novum"))
    inside(f"cd /home/agent; rm -r apps/Logs apps/novum apps/Logs-install apps/{long} apps/hollow")


def test_sockets():
    subprocess.run(["docker", "exec", "-i", "-u", "agent", NAME, "sh", "-c", "mkdir /home/agent/apps/Live; cat > /home/agent/apps/Live/start; chmod +x /home/agent/apps/Live/start"], input=APP, text=True, check=True)
    until(lambda: call("Live/api/x")[0] == 201)
    for port in (PORT, VIEWS):
        s, answer = upgrade("Live/api/socket", port, f"http://127.0.0.1:{port}")
        check(f"a WebSocket is passed on, on port {port}", answer.startswith(b"HTTP/1.1 101 ") and b"\r\nUpgrade: websocket\r\n" in answer and b"\r\nConnection: Upgrade\r\n" in answer and b"\r\nX-Key: abc\r\n" in answer, answer)
        s.sendall(b"a\0b")
        first, big = receive(s, b"A\0B"), b"x" * 3_000_000
        with ThreadPoolExecutor() as pool:
            sent = pool.submit(s.sendall, big + b"!")
            back = receive(s, b"!")
            sent.result()
        check("bytes go both ways as they are, also many", first == b"A\0B" and back == big.upper() + b"!", (first, len(back)))
        s.close()
        check("the app notices when the view is gone", until(lambda: inside("cat /tmp/ended; rm /tmp/ended").startswith("b''"), 5))
    s, _ = upgrade("Live/api/socket", VIEWS, f"http://127.0.0.1:{VIEWS}")
    s.sendall(b"bye")
    check("and the view when the app ends it", s.recv(10) == b"")
    for origin in ("http://evil.test", "null", f"http://127.0.0.1:{PORT}"):
        check(f"a page from {origin} cannot open one", upgrade("Live/api/socket", VIEWS, origin)[1].split()[1] == b"403")
    check("an app that wants none answers as always", b" 201 " in upgrade("Live/api/x", VIEWS, f"http://127.0.0.1:{VIEWS}")[1])


def test_api():
    subprocess.run(["docker", "exec", "-i", "-u", "agent", NAME, "sh", "-c", "mkdir '/home/agent/apps/My api'; cat > '/home/agent/apps/My api/start'; chmod +x '/home/agent/apps/My api/start'"], input=APP, text=True, check=True)
    inside("mkdir -p /home/agent/apps/none/views; echo hi > /home/agent/apps/none/views/main.html")
    until(lambda: call("My%20api/api/x")[0] == 201)
    status, text, headers = call("My%20api/api/a%20b?c=d", "PUT", b"hello")
    check("a call reaches the app as it was sent", status == 201 and json.loads(text) == ["PUT", "/a%20b?c=d", "hello"] and headers["X-Mine"] == "yes", (status, text))
    check("on both ports", call("My%20api/api/x", port=VIEWS)[0] == 201 and call("My%20api/api/x", "DELETE", port=VIEWS)[0] == 201)
    check("the agent can call it from its shell", '["GET", "/x", ""]' in inside("curl -s http://localhost:4100/apps/My%20api/api/x"))
    check("a page from an app cannot act as the page of novum", call("My%20api/api/page")[2]["Content-Security-Policy"] == "sandbox" and not call("My%20api/api/page", port=VIEWS)[2]["Content-Security-Policy"])
    check("other websites cannot call it", call("My%20api/api/x", "POST", b"x", Origin="http://evil.test")[0] == 403 and call("My%20api/api/x", "POST", b"x", Origin=f"http://127.0.0.1:{PORT}")[0] == 201)
    began, times = time.time(), []
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/apps/My%20api/api/slow", timeout=10) as r:
        for _ in r:
            times.append(time.time() - began)
    check("an answer comes in parts, as it is written", len(times) == 3 and times[2] - times[0] > 0.8, times)
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/apps/My%20api/api/forever", timeout=10) as r:
        r.readline()
    check("the app notices when nobody listens any more", until(lambda: "gone" in inside("cat /tmp/gone"), 5))
    check("an app without a start program has no API", call("none/api/x")[0] == 404 and call("nope/api/x")[0] == 404)


def test_silent():
    inside("mkdir /home/agent/apps/silent; cd /home/agent/apps/silent; printf '#!/bin/sh\\nexec sleep 999\\n' > start; chmod +x start")
    until(lambda: inside("pgrep -xf 'sleep 999'").strip())
    check("an app that does not answer is reported", call("silent/api/x")[0] == 502 and "does not answer" in problems().get("apps/silent/api", ""), problems())
    inside("rm -r /home/agent/apps/silent")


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


def test_install():
    """Apps can install what they need. None of that holds up anything else."""
    inside("""mkdir -p /home/agent/apps/Needs /home/agent/apps/Second; cd /home/agent
printf '#!/bin/sh\\necho hi > /tmp/needed; pwd; echo Needs >> /tmp/installs; while [ -e slow ]; do sleep 0.1; done; echo end Needs >> /tmp/installs\\n' > apps/Needs/install
printf '#!/bin/sh\\ncat /tmp/needed >> /tmp/started; exec sleep 3333\\n' > apps/Needs/start; touch apps/Needs/slow
printf '#!/bin/sh\\necho Second >> /tmp/installs; sleep 1; echo end Second >> /tmp/installs\\n' > apps/Second/install; printf '#!/bin/sh\\ntrue\\n' > apps/Second/start
chmod +x apps/Needs/* apps/Second/*""")
    during = until(lambda: inside("cat /tmp/installs") == "Needs\n")
    check("the app waits for it", "Needs" in inside("cat /tmp/installs") and "No such" in inside("cat /tmp/started") and call("Needs/api/x")[0] == 503, inside("cat /tmp/installs /tmp/started"))
    say("install", "echo quick")
    check("an install that runs does not hold up the chat", during and "quick" in outputs("install")[0], chat("install"))      # it runs until slow is gone
    inside("rm /home/agent/apps/Needs/slow")
    check("then it starts", until(lambda: inside("cat /tmp/started") == "hi\n"), inside("cat /tmp/started; ls /run/novum/logs"))
    inside("echo '# more' >> /home/agent/apps/Needs/install")
    check("one runs at a time", until(lambda: "end Second" in inside("cat /tmp/installs")) and all(line == f"end {before}" for before, line in zip(*[iter(inside("cat /tmp/installs").split("\n")[:4])] * 2, strict=True)), inside("cat /tmp/installs"))
    check("it runs again when it changes, and then the app starts again", until(lambda: inside("cat /tmp/started") == "hi\nhi\n"), inside("cat /tmp/started"))
    inside("rm -r /home/agent/apps/Second")


def test_failing_install():
    inside("""mkdir -p /home/agent/apps/Fails; cd /home/agent/apps/Fails; printf '#!/bin/sh\\necho Fails >> /tmp/fails; echo no such package; exit 7\\n' > install
printf '#!/bin/sh\\ntouch /tmp/never; exec sleep 4444\\n' > start; chmod +x install start""")
    check("one that fails is reported, and its app does not start", until(lambda: "exit code 7" in problems().get("apps/Fails/install", "") and "no such package" in problems()["apps/Fails/install"]) and "No such" in inside("ls /tmp/never"), problems())
    inside("touch /home/agent/apps/Fails/install")
    check("it runs again after touch, and not by itself", until(lambda: inside("cat /tmp/fails") == "Fails\nFails\n"), inside("cat /tmp/fails"))
    inside("printf '#!/bin/sh\\ntrue\\n' > /home/agent/apps/Fails/install")
    check("a repaired one lets the app start", until(lambda: "never" in inside("ls /tmp/never") and "No such" not in inside("ls /tmp/never")) and "apps/Fails/install" not in problems(), problems())
    inside("rm -r /home/agent/apps/Fails")


def test_refused():
    say("refused", "mkdir -p /home/agent/apps/Chat/data/plugins/big; cd /home/agent/apps/Chat/data/plugins/big; printf '#!/bin/sh\\n[ $CHAT_ID = refused ] && echo TOO-\"\"BIG; true\\n' > before; chmod +x before",
        "rm -r /home/agent/apps/Chat/data/plugins/big", "true")
    data = finish("refused")
    last = [r[-1]["content"] for r in requests("refused")]
    check("the loop survives a plugin the model refuses", data["messages"][-1]["content"] == "done" and not data["error"], data["error"])
    check("the agent is told why", any("left out of this step" in t and "prompt too long" in t for t in last), last)
    check("the problem goes away once repaired", "the last step" not in data["problems"], data["problems"])
    say("refused2", "echo a long enough start that the title of this chat does not have it", "echo TOO-BIG")
    error = finish("refused2")["error"] or ""
    check("a chat that is itself too big shows what the service said first", error.startswith("Ollama does not accept this: prompt too long\n"), error)
    inside("sed -i s/TOO-BIG/too-big/ /home/agent/apps/Chat/data/chats/refused2.jsonl")
    web("/apps/Chat/api/chats/refused2/again", {})
    data = finish("refused2")
    check("it can go on from there when that is repaired", data["error"] is None and [m["content"] for m in data["messages"] if m["role"] == "user"] == [data["messages"][0]["content"]] and data["messages"][-1]["content"] == "done", data)
    web("/apps/Chat/api/chats/refused2/again", {})
    check("and not when all is answered", len(finish("refused2")["messages"]) == len(data["messages"]))


def test_read_along():
    inside(r"""mkdir -p /home/agent/providers; cat > /home/agent/providers/slowly << 'EOF'
#!/bin/sh
[ "$1" = --list ] && echo one && exit
[ "$1" = --about ] && echo '{"limit": 1000}' && exit
[ "$1" = plain ] && echo '{"message": {"role": "assistant", "content": "all at once"}}' && exit
cat > /dev/null
echo '{"text": "void"}'; echo '{"again": true}'; echo '{"thinking": "h"}'; echo '{"thinking": "m"}'; echo '{"news": 1}'; echo '{"text": "One "}'; echo '{"text": "two"}'
if [ "$1" = sleeps ]; then sleep 1919; fi
until [ -e /tmp/go-on ]; do sleep 0.1; done
echo '{"message": {"role": "assistant", "content": "One two three", "thinking": "hm"}, "tokens_in": 5, "tokens_out": 3}'
EOF
chmod +x /home/agent/providers/slowly""")
    def news(cid, after=0):
        return json.loads(web(f"/apps/Chat/api/chats/{cid}/draft?after={after}")[1])
    def ask_slowly(cid, model):
        inside(f"""echo '{{"provider": "slowly", "model": "{model}"}}' > /home/agent/apps/Chat/data/chats/{cid}.json""")
        web(f"/apps/Chat/api/chats/{cid}", {"text": "count"})
    whole = {"at": 1, "thinking": "hm", "text": "One two"}
    ask_slowly("along", "one")
    check("an answer can be read while it is written", until(lambda: news("along")["draft"] == whole), news("along"))
    check("and is not in the chat yet", [m["role"] for m in chat("along")["messages"]] == ["user"], chat("along"))
    mark, began = news("along")["mark"], time.time()
    threading.Timer(1, inside, ["touch /tmp/go-on"]).start()
    said = news("along", mark)
    check("who waits is told when there is more", said["mark"] != mark and 0.5 < time.time() - began < 9, (said, time.time() - began))
    data = finish("along")
    check("the last line of the provider is the message", (data["messages"][-1]["content"], data["messages"][-1]["thinking"], len(data["messages"])) == ("One two three", "hm", 2) and news("along") == {"running": False, "mark": 0, "draft": None}, data)
    ask_slowly("halfway", "sleeps")
    until(lambda: news("halfway")["draft"] == whole)
    web("/apps/Chat/api/chats/halfway/stop", {})
    check("stop ends it in the middle", until(lambda: not chat("halfway")["running"], 5) and not inside("pgrep -xf 'sleep 1919'").strip())
    data = chat("halfway")
    check("and what was written stays", [(m["content"], m.get("thinking")) for m in data["messages"][1:]] == [("One two\n\n[stopped by the user]", "hm")] and not data["error"], data)
    ask_slowly("at-once", "plain")
    check("a provider can give it all at once", finish("at-once")["messages"][-1]["content"] == "all at once", chat("at-once"))


def test_views():
    check("a new agent has no copy of what novum comes with", "Chat" in blank and not {"look", "ollama", "start", "views"} & {*blank}, blank)
    inside('''cd /home/agent/apps; mkdir -p "To do/views" "To do/data" empty two/views; echo "<title>First &amp; best</title>" > two/views/a.html; echo b > two/views/b.html; echo '<p>hello' > "To do/views/main.html"; echo '{"a": 1}' > "To do/data/items.json"
echo secret > /home/agent/apps/secret.json''')
    def listed():
        return json.loads(web("/api/views")[1])
    found = {v["name"]: v for v in listed()["views"] if v["app"] != "Chat"}
    check("views are listed", found["To do/main"]["page"] == "views/main.html" and not found["To do/main"]["problem"], found)
    check("an app with nothing in it is reported", found["empty"]["problem"] and until(lambda: "it needs" in problems().get("apps/empty", "")), found)
    check("an app can have more views, with titles of their own", {n: (v["title"], v["page"]) for n, v in found.items() if v["app"] == "two"} == {"two/a": ("First & best", "views/a.html"), "two/b": ("two/b", "views/b.html")}, found)
    path = "/apps/To%20do/"
    check("a view is served on its own port", "hello" in web(path + "views/main.html", port=VIEWS)[1] and "const novum" in web("/novum.js", port=VIEWS)[1] and web(path + "views/main.html")[0] == 404 and web(path, port=VIEWS)[0] == 404)
    check("a view's data can be read", json.loads(web(path + "data/items.json", port=VIEWS)[1]) == {"a": 1})
    check("and saved", web(path + "data/items.json", ["é"], port=VIEWS)[0] == 200 and inside("cat '/home/agent/apps/To do/data/items.json'").split() == ["[", '"é"', "]"], inside("ls -la '/home/agent/apps/To do'"))
    check("only data files can be saved", all(web(p, "x", port=VIEWS)[0] in (400, 404) for p in (path + "views/main.html", path + "x.json", path + "data/..%2fx.json", path + "..%2fx.json", "/apps/../x.json", "/apps/nope/x.json")) and inside("cat '/home/agent/apps/To do/views/main.html'; ls /home/agent/x.json /home/agent/apps/x.json").count("No such") == 2 and "hello" in inside("cat '/home/agent/apps/To do/views/main.html'"))
    check("files outside a view are not served", all(web(p, port=VIEWS)[0] == 404 for p in (path + "..%2fsecret.json", "/../layout.json", "/apps/../layout.json", "/apps/%2e%2e/layout.json", "/apps/secret.json", "/", "/api/nothing")))
    check("a view can use the chats", web("/apps/Chat/api/chats", port=VIEWS)[0] == 200)
    check("Chat's views come from there too, and none from the page's port", "chats.follow(" in web("/apps/Chat/views/chat.html", port=VIEWS)[1] and web("/apps/Chat/views/chat.html")[0] == 404 and web("/apps/Chat/../../server/main.py", port=VIEWS)[0] == 404)
    check("an error inside a view is reported", web("/api/problems", {"view": "To do/main", "problem": "x is not defined"}, port=VIEWS)[0] == 200 and problems().get("apps/To do/main in the browser") == "x is not defined", problems())
    def was():
        return next(v["changed"] for v in listed()["views"] if v["name"] == "To do/main")
    before = was()
    inside("echo 1 > '/home/agent/apps/To do/data/other.js'")
    check("new data does not load a view again", was() == before)
    inside("mkdir '/home/agent/apps/To do/js'; echo 1 > '/home/agent/apps/To do/js/a.js'")
    check("a changed file does", was() != before)
    check("the error is forgotten then", until(lambda: "apps/To do/main in the browser" not in problems()), problems())
    check("other websites cannot post", web("/apps/Chat/api/chats/evil", {"text": "x"}, "text/plain")[0] in (400, 502) and web(path + "data/items.json", "x", "text/plain", VIEWS)[0] == 400)      # 502 if Chat hangs up before it is sent all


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


def run(path, args, kind="application/json"):
    """Run a program the way a view does. Gives the status, and each line of the answer."""
    status, text = web(path, args, kind, VIEWS)
    return status, [json.loads(line) for line in text.splitlines()]


def test_programs():
    inside("""mkdir -p /home/agent/apps/P/bin /home/agent/apps/P/.hid /home/agent/apps/P/views; cd /home/agent/apps/P; echo hi > views/main.html
printf '#!/bin/sh\\nprintf "%%s|" "$@"; pwd; echo oops >&2' > show
printf '#!/bin/sh\\necho partly; exit 3' > bin/fail
printf '#!/usr/bin/env python3\\nimport time\\nfor i in range(3): print(i); time.sleep(.5)' > slow
printf '#!/bin/sh\\nsleep 1717 & echo started' > leaves
printf '#!/bin/sh\\necho on; exec sleep 1818' > forever
printf 'no first line' > strange; printf '#!/no/such\\n' > nothing
printf '#!/bin/sh\\necho from a tool' > /home/agent/tools/viewtool; echo '#!/bin/sh' > plain; echo secret > /home/agent/outside
chmod +x show bin/fail slow leaves forever strange nothing /home/agent/tools/viewtool; cp show .hid/show; cp show .dot
ln -s /usr/bin/id link; ln -s /usr/bin dirlink; ln -s /usr/bin /home/agent/apps/L; ln -s /home/agent/tools/viewtool toollink""")
    code, lines = run("/apps/P/show", ["a b", "$(id)", "; ls", "*", ""])
    out = "".join(line.get("out", "") for line in lines)
    check("a view's program runs in its folder, with its arguments as they are", code == 200 and out == "a b|$(id)|; ls|*||/home/agent/apps/P\n", lines)
    check("errors are kept apart, and the exit code comes last", {"err": "oops\n"} in lines and lines[-1] == {"code": 0}, lines)
    check("a failure gives the output and the exit code", run("/apps/P/bin/fail", [])[1] == [{"out": "partly\n"}, {"code": 3}])
    check("tools can be run too, also by a link", all(run(p, [])[1][0] == {"out": "from a tool\n"} for p in ("/apps/P/viewtool", "/apps/P/toollink")))
    check("a program that cannot start is a failure", all(run(p, [])[1][-1]["code"] not in (0, None) for p in ("/apps/P/strange", "/apps/P/nothing")), run("/apps/P/strange", []))
    no = ["/apps/P/link", "/apps/P/dirlink/id", "/apps/L/id", "/apps/P/..%2f..%2f..%2fusr%2fbin%2fid", "/apps/P/%2fusr%2fbin%2fid", "/apps/P/plain", "/apps/P/views/main.html", "/apps/P/.dot", "/apps/P/.hid/show", "/apps/P/bin", "/apps/P/none", "/apps/P/bin/../../../../usr/bin/id"]
    check("nothing else can be run", all(run(p, [])[0] == 404 for p in no), [(p, run(p, [])) for p in no])
    check("arguments must be a list of texts", all(run("/apps/P/show", a)[0] == 400 for a in ("a b", {"a": 1}, [1], [["a"]], ["a\0b"])))
    check("other websites cannot run programs", run("/apps/P/show", [], "text/plain")[0] == 400)
    check("and not on the page's port", web("/apps/P/show", [])[0] == 400 and web("/api/P/show", [], port=VIEWS)[0] == 400)
    req, began, times = urllib.request.Request(f"http://127.0.0.1:{VIEWS}/apps/P/slow", b"[]", {"Content-Type": "application/json"}), time.time(), []
    with urllib.request.urlopen(req, timeout=10) as r:
        for _ in r:
            times.append(time.time() - began)
    check("lines come while it runs", len(times) == 4 and times[2] - times[0] > 0.8, times)
    began = time.time()
    check("something it leaves running does not hold it up", run("/apps/P/leaves", [])[1] == [{"out": "started\n"}, {"code": 0}] and time.time() - began < 3 and inside("pgrep -xf 'sleep 1717'").strip())
    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{VIEWS}/apps/P/forever", b"[]", {"Content-Type": "application/json"}), timeout=10) as r:
        r.readline()
        going = inside("pgrep -xf 'sleep 1818'").strip()
    check("a program stops when its view goes away", going and until(lambda: not inside("pgrep -xf 'sleep 1818'").strip(), 5), going)
    def was():
        return next(v["changed"] for v in json.loads(web("/api/views")[1])["views"] if v["name"] == "P/main")
    before = was()
    inside("cd /home/agent/apps/P; echo x > chart.png; echo x > cache.db; echo x > notes.txt")
    check("a file that a program writes does not load the view again", was() == before)
    inside("echo '# new' >> /home/agent/apps/P/show")
    check("a changed program does", was() != before)


def test_layout():
    def now():
        return json.loads(web("/api/views")[1])
    first = now()
    names = [p["tabs"] for p in first["layout"]["docked"]["row"]]
    check("the first layout has the history and the chat", names == [["Chat/history"], ["Chat/chat"]] and "Chat/history" in inside("cat /home/agent/layout.json"), first)
    place = {"docked": {"tabs": ["Chat/chat"]}, "windows": [{"tabs": ["Chat/history"], "left": 10}], "closed": []}
    check("the page can save a layout", web("/api/layout", {"layout": place, "version": first["version"]})[0] == 200 and now()["layout"] == place, now())
    check("but not over a change it has not seen", web("/api/layout", {"layout": place, "version": "1"})[0] == 409)
    inside("""echo '{"docked": {"row": [{"tabs": ["Chat/chat"], "size": 2, "mine": 1}]}, "mine": 2, "fill": "Notes"}' > /home/agent/layout.json""")
    check("extra keys in a layout are left to the page", now()["layout"]["mine"] == 2 and not now()["problem"], now())
    unusable = ["[]", "{}", '{"docked": {"row": [5]}}', '{"docked": {"tabs": "Chat"}}', '{"docked": {"tabs": ["a"], "size": "big"}}', '{"windows": {}}', '{"windows": [], "closed": 1}', '{"windows": [], "header": 1}', '{"docked": NaN}', '{"docked":' + "[" * 100000, '{"docked":']
    check("one that cannot be used is reported", all(inside(f"cat > /home/agent/layout.json <<'X'\n{u}\nX") == "" and now()["layout"] is None and now()["problem"] for u in unusable))
    inside("echo 'body { color: red }' > /home/agent/style.css")
    parts = re.findall(r'(?:src|href)="(/[^"]+)"', web("/")[1])
    for part in parts:        # the modules that each file names are found on the way
        parts += [p for p in (f"/windows/{name}" for name in re.findall(r'^import .* from "\./([^"]+)"', web(part)[1], re.M)) if p not in parts]
    check("every file of the page is there, and nothing else of the core", "/windows/sync.js" in parts and all(web(p)[0] == 200 for p in parts) and web("/windows/../../server/main.py")[0] == web("/windows/")[0] == 404, parts)
    check("the page gets the agent's style", now()["style"] and "red" in web("/style.css")[1])
    check("a broken layout file is reported", now()["layout"] is None and "cannot be read" in now()["problem"], now())
    until(lambda: "/home/agent/layout.json" in problems())
    say("layout", "true")
    finish("layout")
    check("and the agent is told", "layout.json" in requests("layout")[-1][-1]["content"], requests("layout")[-1][-1])
    check("reset works on a broken file", web("/api/layout/reset", {})[0] == 200 and [p["tabs"] for p in now()["layout"]["docked"]["row"]] == names and not now()["problem"], now())
    check("and turns the style off", now()["style"] is None and web("/style.css")[0] == 404)
    check("both are kept", "docked" in inside("cat /home/agent/layout.old.json") and "red" in inside("cat /home/agent/style.old.css"))
    inside("echo 'body { color: blue }' > /home/agent/style.css")
    web("/api/layout/reset", {})
    check("a reset can be undone", web("/api/layout/undo", {})[0] == 200 and "blue" in web("/style.css")[1] and web("/api/layout/undo", {})[0] == 409)
    styled = "/* :root { color-scheme: x } */\n:root {\n  --gap: 1px;   /* mine */\n}\n@media print { :root { color-scheme: light } }"
    inside(f"cat > /home/agent/style.css <<'X'\n{styled}\nX")
    check("the user can make it dark", web("/api/scheme", {"scheme": "dark"})[0] == 200 and "{\n  color-scheme: dark;\n  --gap: 1px;" in web("/style.css")[1] and inside("stat -c %U /home/agent/style.css") == "agent\n", web("/style.css")[1])
    check("then light, and as the screen is, and the rest stays", web("/api/scheme", {"scheme": "light"})[0] == 200 and "color-scheme: dark" not in web("/style.css")[1] and web("/api/scheme", {"scheme": None})[0] == 200 and web("/style.css")[1] == styled + "\n", web("/style.css")[1])
    inside("rm /home/agent/style.css")
    check("without a style there is one only while it is needed", web("/api/scheme", {"scheme": "dark"})[0] == 200 and "dark" in web("/style.css")[1] and web("/api/scheme", {"scheme": None})[0] == 200 and now()["style"] is None)
    check("nothing else can be set", web("/api/scheme", {"scheme": "red; }"})[0] == 400 and now()["style"] is None)
    check("other websites cannot reset", web("/api/layout/reset", {}, "text/plain")[0] == 400)


def test_looks():
    def now():
        return json.loads(web("/api/views")[1])["look"]
    def ids():
        return [look["id"] for look in json.loads(web("/api/looks")[1])]
    ours = ["slate", "forest", "indigo", "plum"]
    looks = json.loads(web("/api/looks")[1])
    tokens = [set(re.findall(r"(--(?:color|shadow)-[\w-]+):", look["css"])) for look in looks]
    check("novum comes with looks, and each sets every color", ids() == ours and tokens[0] and all(t == tokens[0] for t in tokens), looks)
    check("it starts with the first one", now() == {"name": "slate", "picked": False, "version": None} and web("/look.css")[0] == 404, now())
    check("the user can pick one", web("/api/look", {"look": "forest"})[0] == 200 and now()["name"] == "forest" and "Forest" in web("/look.css")[1])
    check("but not one that is not there", web("/api/look", {"look": "../../server/main"})[0] == web("/api/look", {})[0] == 404 and now()["name"] == "forest")
    inside("echo ':root { --color-page: red }' > /home/agent/looks/warm-sand.css; echo '{\"look\": \"warm-sand\"}' > /home/agent/look.json")
    check("the agent can add one and put it on", "warm-sand" in ids() and now()["name"] == "warm-sand" and "red" in web("/look.css")[1], now())
    before = now()["version"]
    inside("echo ':root { --color-page: blue }' > /home/agent/looks/warm-sand.css")
    check("a change of it is seen", now()["version"] != before)
    inside("rm /home/agent/looks/warm-sand.css")
    check("without its file the first one is on, and that is reported", now()["name"] == "slate" and until(lambda: "warm-sand" in problems().get("/home/agent/look.json", "")), problems())
    inside("echo '[' > /home/agent/look.json")
    check("one that cannot be read is reported too", now()["name"] == "slate" and until(lambda: "cannot be read" in problems().get("/home/agent/look.json", "")), problems())
    web("/api/look", {"look": "plum"})
    check("picking one repairs it", now()["name"] == "plum" and until(lambda: "/home/agent/look.json" not in problems()), problems())
    check("a reset turns it off, and can be undone", web("/api/layout/reset", {})[0] == 200 and now()["name"] == "slate" and web("/api/layout/undo", {})[0] == 200 and now()["name"] == "plum")
    web("/api/look", {"look": "slate"})


def test_waiting():
    say("wait", ["sleep 7; echo slept", 600])
    until(lambda: chat("wait")["messages"])
    web("/apps/Chat/api/chats/wait", {"text": "one more thing"})
    check("a message sent during work is shown as waiting", [m["content"] for m in chat("wait")["waiting"]] == ["one more thing"])
    data = finish("wait")
    going = inside("pgrep -xf 'sleep 7'").strip()
    check("and is read at once, while the command goes on", going and "the user sent a message" in data["messages"][2]["content"] and [m["role"] for m in data["messages"]] == ["user", "assistant", "tool", "user", "assistant"] and not data["waiting"], data["messages"])
    check("and the command still finishes", until(lambda: any(m["role"] == "system" and "slept" in m["content"].split("The end of it:")[-1] for m in chat("wait")["messages"])), chat("wait")["messages"])


def test_side():
    say("trunk", "echo one", ["sleep 6; echo slow", 600])
    until(lambda: len(chat("trunk")["messages"]) == 4)      # the second command runs now
    before = chat("trunk")["messages"]
    web("/apps/Chat/api/chats/trunk_side_1", {"text": '["echo aside"]', "from": "trunk"})
    side = finish("trunk_side_1")["messages"]
    check("a side chat begins with all that the other chat holds", side[:4] == before, side)
    check("a command that still runs there is closed here", side[4]["role"] == "tool" and "runs in the other chat" in side[4]["content"], side[4])
    check("a message marks where the side chat starts", side[5]["role"] == "system" and side[5].get("side") == "trunk" and "/home/agent/apps/Chat/data/chats/trunk.jsonl" in side[5]["content"], side[5])
    check("and it answers what was asked there", [m["role"] for m in side[6:]] == ["user", "assistant", "tool", "assistant"] and side[8]["content"].startswith("aside") and side[9]["content"] == "done", side[6:])
    web("/apps/Chat/api/chats/trunk_side_1", {"text": "and one more", "from": "trunk"})
    more = finish("trunk_side_1")["messages"]
    check("the next message goes on in it", len(more) == len(side) + 2 and sum("side" in m for m in more) == 1, more)
    trunk = finish("trunk")["messages"]
    check("the other chat goes on by itself", trunk[:4] == before and [m["role"] for m in trunk[4:]] == ["tool", "assistant"] and "aside" not in json.dumps(trunk), trunk)
    own = [json.loads(line) for line in inside("cat /home/agent/apps/Chat/data/chats/trunk_side_1.jsonl").splitlines()]
    check("its file has only what is its own, and where it goes on from", own[0] == {"from": "trunk", "until": before[3]["time"]} and [m["content"] for m in own[1:]] == [m["content"] for m in more[4:]], own)
    inside("""cd /home/agent/apps/Chat/data/chats; (echo '{"role": "system", "content": "short"}'; tail -n +5 trunk.jsonl) > /tmp/short; cat /tmp/short > trunk.jsonl""")
    check("it still knows where that was when the other chat was made shorter", [m["content"] for m in chat("trunk_side_1")["messages"]] == ["short"] + [m["content"] for m in more[4:]], chat("trunk_side_1")["messages"])
    for source in ("nothing", "../trunk", 7):
        web("/apps/Chat/api/chats/alone_side_1", {"text": "hello", "from": source})
    alone = finish("alone_side_1")["messages"]
    check("a chat that is not there is not copied", [m["content"] for m in alone if m["role"] != "assistant"] == ["hello"] * 3, alone)


def test_from_side():
    """What came out of a side chat goes to the chat that it belongs to."""
    def tell(text):
        status = web("/apps/Chat/api/chats/asker", {"text": text, "side": "asker_side_1"})[0]
        found = next((m["from_side"] for m in reversed(finish("asker")["messages"]) if "from_side" in m), {"note": ""})
        return status, found, [m for m in requests("asker")[-1] if m["role"] == "user"][-1]["content"]
    say("asker")
    near = finish("asker")["messages"][-1]["time"]
    web("/apps/Chat/api/chats/asker_side_1", {"text": '["echo one > /tmp/asker"]', "from": "asker", "about": {"words": "some words", "time": near}})
    finish("asker_side_1")
    side = json.loads(web("/apps/Chat/api/chats/asker/sides")[1])
    check("a chat lists its side chats", [(s["id"], s["words"], s["about"], s["at"], s["talk"]) for s in side] == [("asker_side_1", "some words", near, 2, [{"asked": '["echo one > /tmp/asker"]', "answer": "done"}])], side)
    check("the agent knows there what it is about", "from your answer to “[]”:\n> some words" in chat("asker_side_1")["messages"][2]["content"], chat("asker_side_1")["messages"])
    status, found, sent = tell("")
    check("the other chat is told the words, what was said and done, and where all of it is", status == 200 and all(x in sent for x in ("> some words", 'User: ["echo one > /tmp/asker"]\nYou: done', "- echo one > /tmp/asker", "/chats/asker_side_1.jsonl", "expects a reply")), sent)
    web("/apps/Chat/api/chats/asker_side_1", {"text": "[]"})
    finish("asker_side_1")
    status, found, sent = tell("and this")
    check("the next time only what is new, before what the user writes with it", found["questions"] == 1 and "echo one" not in found["note"] and "</system-message>\n\nand this" in sent, (found, sent))
    check("a side chat of another chat is not taken", web("/apps/Chat/api/chats/trunk", {"text": "x", "side": "asker_side_1"})[0] == 400)


def test_names():
    """A chat can be named, and deleted while it works."""
    def listed():
        return {c["id"]: c["title"] for c in json.loads(web("/apps/Chat/api/chats")[1])}
    say("named", "echo one")
    finish("named")
    web("/apps/Chat/api/chats/named/title", {"title": " My \n chat "})
    check("a chat can have a name", listed()["named"] == "My chat" and json.loads(inside("cat /home/agent/apps/Chat/data/chats/named.json"))["title"] == "My chat", listed())
    web("/apps/Chat/api/chats/named/title", {"title": ""})
    check("without one, it is called after its first words", listed()["named"] == '["echo one"]', listed())
    inside("sed -i 's/echo one/echo two/' /home/agent/apps/Chat/data/chats/named.jsonl")
    check("also when somebody edits those", listed()["named"] == '["echo two"]', listed())
    check("a chat that is not there cannot be named", web("/apps/Chat/api/chats/nobody/title", {"title": "x"})[0] == 400 and "nobody" not in inside("ls /home/agent/apps/Chat/data/chats"))
    web("/apps/Chat/api/chats/named/title", {"title": "again"})
    web("/apps/Chat/api/chats/named_side_1", {"text": '[["sleep 66", 600]]', "from": "named"})
    say("named", ["sleep 65; touch /tmp/named", 600], "touch /tmp/named")
    until(lambda: inside("pgrep -xf 'sleep 66'").strip() and inside("pgrep -f 'sleep 65'").strip())
    web("/apps/Chat/api/chats/named/delete", {})
    check("deleting a chat ends what it does", until(lambda: not inside("pgrep -xf 'sleep 6[56]'").strip(), 5), inside("pgrep -af 'sleep 6'"))
    time.sleep(1)
    check("and leaves nothing of it or its side chats", not {"named", "named_side_1"} & {*listed()} and "named" not in inside("ls /home/agent/apps/Chat/data/chats; ls /tmp/named 2>/dev/null"), listed())
    say("named", "echo two")
    check("its id can be used again", len(finish("named")["messages"]) == 4 and listed()["named"] == '["echo two"]', chat("named"))


def test_sent_files():
    api = f"http://127.0.0.1:{PORT}/apps/Chat/api/chats"
    def send(cid, name, content, kind="application/octet-stream"):
        req = urllib.request.Request(f"{api}/{cid}/files/{name}", content, {"Content-Type": kind})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)["path"]
    folder = "/home/agent/apps/Chat/data/files/sent"
    one, two, up = send("sent", "my%20notes.txt", b"one"), send("sent", "my%20notes.txt", b"two"), send("sent", "..%2F..%2Fup", b"up")
    check("files with the same name are both kept", [one, two] == [f"{folder}/my notes.txt", f"{folder}/my notes-2.txt"] and inside(f"cat '{one}' '{two}'") == "onetwo", (one, two))
    check("a name cannot lead out of the folder", up.startswith(f"{folder}/") and up.count("/") == folder.count("/") + 1, up)
    picture = send("sent", "p.png", b"\x89PNG\r\n\x1a\nrest")
    check("only what was sent in this chat goes with a message", web("/apps/Chat/api/chats/sent", {"text": "x", "files": ["/etc/passwd"]})[0] == web("/apps/Chat/api/chats/other", {"text": "x", "files": [one]})[0] == 400)
    web("/apps/Chat/api/chats/sent", {"text": "", "files": [one, picture], "images": [picture]})
    data, last = finish("sent"), requests("sent")[-1][-1]
    check("the agent is told where they are, and sees the pictures", last["role"] == "user" and one in last["content"] and picture in last["content"] and last["images"] == ["iVBORw0KGgpyZXN0"], last)
    check("what is saved is only what the user sent", {**data["messages"][0], "time": 0} == {"role": "user", "content": "", "files": [one, picture], "images": [picture], "time": 0}, data["messages"][0])
    title = next(c["title"] for c in json.loads(web("/apps/Chat/api/chats")[1]) if c["id"] == "sent")
    check("a chat that begins without words is called after its files", title == "my notes.txt, p.png", title)
    web("/apps/Chat/api/chats/sent/delete", {})
    check("they are deleted with the chat", "No such file" in inside(f"ls {folder}"))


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
    check("each tool is in the system message with its first comment, but for the shell", all(f"\n- {t}: " in system for t in ("biggest: biggest FOLDER", "log", "look", "secrets")) and "- shell: " not in system, system[-900:])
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


def test_user():
    """The agent is an ordinary user with sudo. It cannot stop or change novum by accident."""
    page = json.loads(web("/api/views")[1])
    web("/api/layout", {"layout": page["layout"], "version": page["version"]})
    inside("""mkdir -p /home/agent/apps/Root/views; cd /home/agent/apps/Root; echo hi > views/main.html; printf '#!/bin/sh\\nid -un; echo oops >> /dev/stderr; [ -w $NOVUM_DATA ] && echo can save\\n' > who; cp who start
printf '#!/bin/sh\\nid -un; sudo sh -c "id -un; echo hi > /etc/installed; echo \\\\$HOME"\\n' > install; chmod +x who start install""")
    check("the programs of an app run as the user agent", until(lambda: log("Root") == "[starting]\nagent\noops\ncan save\n"), log("Root"))
    check("an install does too, and can use sudo", (inside("cat /etc/installed"), log("Root-install")) == ("hi\n", "[starting]\nagent\nroot\n/root\n[exit code 0]\n"), log("Root-install"))
    web("/apps/Root/data/saved.json", {"a": 1}, port=VIEWS)
    lines = run("/apps/Root/who", [])[1]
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
    check("and novum does not notice", web("/")[0] == 200 and inside("pgrep -f core/server/main.py") == core and recovering() is False and "novum stopped" not in inside("cat /run/novum/logs/novum.log"), inside("cat /run/novum/logs/novum.log")[-2000:])
    inside("rm -r /home/agent/apps/Killer /home/agent/apps/Root")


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
    inside("""echo '{"role": "user", "content": "sent before the restart"}' > /home/agent/apps/Chat/data/chats/cut.waiting""")
    pid = inside("pgrep -f apps/Chat/main.py").split()[0]
    inside(f"sudo pkill -f core/server/main.py; kill -9 {pid}")
    time.sleep(1)
    until(lambda: web("/apps/Chat/api/chats")[0] == 200)
    data = finish("cut")
    said = [m.get("content") for m in data["messages"]]
    check("work goes on after a restart", any("after restart" in s and "exit code" in s for s in said) and any("this command was interrupted" in s for s in said), said)
    check("a waiting message survives a restart", "sent before the restart" in said, said)
    check("the agent is told that a restart interrupted a background command", any("was interrupted. It may still be running. It was: sleep 62" in m["content"] for m in finish("behind")["messages"]), chat("behind"))
    check("a stopped chat stays stopped", chat("stopped")["messages"][-1]["content"] == "[stopped by the user]" and not chat("stopped")["running"])
    check("what is installed is not installed again", until(lambda: inside("pgrep -xf 'sleep 3333'").strip()) and inside("cat /tmp/before") == inside("cat /tmp/installs | wc -l"), inside("cat /tmp/installs"))
    check("one copy of each start program runs after a restart", until(lambda: len(inside("pgrep -xf 'sleep 2222'").split()) == 1), inside("pgrep -af 'sleep 2222'"))


def back():
    """Wait until novum and the chat answer, after a restart."""
    time.sleep(1.5)
    return until(lambda: web("/apps/Chat/api/chats")[0] == 200, 40)


def recovering():
    return json.loads(web("/api/views")[1])["recovery"]


def pick(provider, model, cid=None):
    return web(f"/apps/Chat/api/chats/{cid}/model" if cid else "/apps/Chat/api/model", {"provider": provider, "model": model})[0]


def claude(cid):
    """What Claude was sent in this chat."""
    return [r for r in map(json.loads, inside("cat /tmp/claude.jsonl").splitlines()) if f"/chats/{cid}.jsonl" in r["body"]["system"][0]["text"]]


def test_models():
    def models(tool):
        return json.loads(web(f"/apps/Chat/api/model/{tool}")[1])
    def now(cid=None):
        said = json.loads(web(f"/apps/Chat/api/chats/{cid}/model" if cid else "/apps/Chat/api/model")[1])
        return said["provider"], said["model"]
    picked = "/home/agent/model.json"
    inside(f"mv {picked} /tmp/model.json")
    web("/apps/Chat/api/chats/none", {"text": "hello"})
    check("without a model, the user is told to pick one", (finish("none")["error"] or "").startswith("There is no model yet.") and now() == now("none") == (None, None), chat("none"))
    check("and picks it in the chat", pick("ollama", "fake", "none") == 200 and now() == now("none") == ("ollama", "fake"), now())
    web("/apps/Chat/api/chats/none/again", {})
    check("which then goes on", finish("none")["messages"][-1]["content"] == "done", chat("none"))
    known = {p["id"]: (p["name"], p["ready"]) for p in json.loads(web("/apps/Chat/api/providers")[1])}
    check("the providers say what they are called and if they are connected", len(known) == 10 and known["ollama"] == ("Ollama", True) and known["xai"] == ("xAI", False), known)
    check("a tool lists its models", models("ollama") == {"models": ["blind", "fake"], "problem": None}, models("ollama"))       # and not those that can use no tools
    check("one that cannot says why", "There is no key" in models("anthropic")["problem"] and not models("anthropic")["models"], models("anthropic"))
    inside("mkdir -p /home/agent/keys; echo key > /home/agent/keys/anthropic; mkdir -p /home/agent/apps/Chat/data/plugins/limit; printf '#!/bin/sh\\necho $TOKENS_USED of $TOKENS_LIMIT > /tmp/limit\\n' > /home/agent/apps/Chat/data/plugins/limit/after; chmod +x /home/agent/apps/Chat/data/plugins/limit/after")
    check("only models that work are listed", models("anthropic")["models"] == ["claude-new", "claude-small"], models("anthropic"))
    check("a model that is not there cannot be picked", pick("none", "x") == 400 and pick("ollama", "") == 400 and pick("ollama", 5) == 400)

    say("models", "echo from ollama")
    finish("models")
    check("a pick is saved in the file", pick("anthropic", "claude-new") == 200 and json.loads(inside(f"cat {picked}")) == {"provider": "anthropic", "model": "claude-new"}, inside(f"cat {picked}"))
    check("a chat keeps the model it has when another one is picked for new ones", now("models") == ("ollama", "fake") == now("models_side_1") and now("new") == ("anthropic", "claude-new"), (now("models"), now("new")))
    check("a side question has the model of its chat", pick("anthropic", "claude-new", "models_side_1") == 400 and pick("anthropic", "claude-new", "models") == 200 and now("models_side_1") == ("anthropic", "claude-new"), now("models"))
    say("models", "echo one", "printf '\\211PNG\\r\\n\\032\\nrest' > /tmp/m.png; look /tmp/m.png", "echo three")
    data = finish("models")
    sent = [r["body"] for r in claude("models")]
    check("Claude goes on with a chat that another model began", data["messages"][-1]["content"] == "claude is done" and data["messages"][-1]["thinking"] and not data["error"], data["error"] or data["messages"][-1])
    check("it gets its own words back as they were, with the thinking", [b["type"] for b in sent[-1]["messages"][-2]["content"]] == ["thinking", "tool_use"] and json.dumps(sent[-1]).count("signature") == 3, sent[-1])
    check("a picture is in the result", [b["type"] for b in sent[2]["messages"][-1]["content"][0]["content"]] == ["text", "image"], sent[2]["messages"][-1])
    check("the size of the chat is of the model in use", until(lambda: inside("cat /tmp/limit").strip() == "110 of 200000"), inside("cat /tmp/limit"))
    check("what a tool keeps for itself is in the file, not on the page", "signature" in inside("cat /home/agent/apps/Chat/data/chats/models.jsonl") and "signature" not in json.dumps(data))
    pick("ollama", "fake", "models")
    say("models", "echo back")
    data, back = finish("models"), requests("models")[-1]
    check("and the other one goes on after Claude", data["messages"][-1]["content"] == "done" and not data["error"] and "anthropic" not in json.dumps(back[1:]) and all(m.get("tool_call_id") for m in back if m["role"] == "tool"), data["error"] or back)

    pick("anthropic", "claude-new", "models")
    inside("""sed -i 's/claude is done/shorter/; s/echo three/echo 3/; /"echo one"/{n;d}' /home/agent/apps/Chat/data/chats/models.jsonl
printf '%s\\n' '{"role": "assistant", "content": "an old answer"}' '{"role": "tool", "content": "of nothing"}' '{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "a.b", "arguments": "text"}}, {"function": {}}]}' '{"role": "tool", "content": "first"}' > /home/agent/apps/Chat/data/chats/edited.jsonl""")
    say("models", "true")
    say("edited", "true")
    data, other = finish("models"), finish("edited")
    check("a chat that somebody edited still works", data["messages"][-1]["content"] == other["messages"][-1]["content"] == "claude is done", data["error"] or other["error"])
    text = json.dumps(claude("models")[-1]["body"])
    check("and the edit counts", "shorter" in text and "echo three" not in text and "result is not known" in text, text[-3000:])

    # To ask again takes a few seconds, so all that is asked again is at the same time
    pick("anthropic", "claude-new")
    for word in ("CUT", "REFUSE", "BREAK"):
        web(f"/apps/Chat/api/chats/claude{word}", {"text": word})
    def printed(tool, model):
        asked = {"messages": [{"role": "system", "content": "read along"}, {"role": "user", "content": "BREAK"}]}
        return [json.loads(line) for line in inside(f"ANTHROPIC_API_KEY=key /core/built-in/providers/{tool} {model} <<< '{json.dumps(asked)}'").splitlines()]
    expected = (("ollama", "fake", [{"thinking": "hm"}, {"text": "do"}, {"again": True}, {"thinking": "hm"}, {"text": "do"}, {"text": "ne"}]),
                ("anthropic", "claude-new", [{"thinking": "thought 1"}, {"again": True}, {"thinking": "thought 1"}, {"text": "claude is"}, {"text": " done"}]))
    with ThreadPoolExecutor() as pool:
        answers = list(pool.map(lambda e: printed(*e[:2]), expected))
    for (tool, _, pieces), (*before, last) in zip(expected, answers, strict=True):
        said = {k: "".join(p.get(name, "") for p in before[before.index({"again": True}):]) for k, name in (("content", "text"), ("thinking", "thinking"))}
        check(f"{tool} prints pieces of the answer as they come, says when it asks again, and ends with the message", before == pieces and {k: last["message"][k] for k in said} == said, [before, last])

    pick("ollama", "blind")
    say("blind", "printf '\\211PNG\\r\\n\\032\\nrest' > /tmp/q.png; look /tmp/q.png")
    finish("blind")
    check("a model that cannot see is told so", "picture not shown, blind cannot see pictures: /tmp/q.png" in requests("blind")[-1][-1]["content"] and "images" not in requests("blind")[-1][-1], requests("blind")[-1][-1])
    pick("anthropic", "claude-new")
    data = finish("claudeCUT")
    check("an answer that is cut off says so, and runs no half command", "cut off here: max_tokens" in data["messages"][-1]["content"] and not data["messages"][-1].get("tool_calls"), data["messages"][-1])
    check("a refusal is explained", "Claude refuses" in (finish("claudeREFUSE")["error"] or ""), chat("claudeREFUSE"))
    check("an answer that breaks on the way is asked for again", finish("claudeBREAK")["messages"][-1]["content"] == "claude is done", chat("claudeBREAK"))
    wrong = [r["wrong"] for r in map(json.loads, inside("cat /tmp/claude.jsonl").splitlines()) if r["wrong"]]
    check("Claude is never sent what it does not take", not wrong, wrong)

    inside("echo bad > /home/agent/keys/anthropic")
    web("/apps/Chat/api/chats/badkey", {"text": "hello"})
    check("a wrong key is an error the user sees, and no other model answers", "invalid x-api-key" in (finish("badkey")["error"] or "") or "headers" in (chat("badkey")["error"] or ""), chat("badkey"))
    check("the picker says so too", "invalid x-api-key" in models("anthropic")["problem"], models("anthropic"))

    inside("""cat > /home/agent/providers/parrot <<'X'
#!/bin/sh
# A model that says one thing
case $1 in --list) echo polly;; --about) echo '{"limit": 7}';; *) echo "{\\"message\\": {\\"content\\": \\"$1 wants a cracker\\"}}";; esac
X
chmod +x /home/agent/providers/parrot; echo '{"provider": "parrot", "model": "polly"}' > /home/agent/model.json""")
    web("/apps/Chat/api/chats/parrot1", {"text": "hello"})
    check("a tool the agent makes is one program, and is in the picker", finish("parrot1")["messages"][-1]["content"] == "polly wants a cracker" and models("parrot")["models"] == ["polly"], chat("parrot1"))
    inside("printf '#!/bin/sh\\nexit 1\\n' > /home/agent/providers/parrot")
    say("parrot1", "true")
    data = finish("parrot1")
    check("if it fails, no other model answers", (data["error"] or "").startswith("The program parrot does not work.") and data["messages"][-1]["role"] == "user", data)
    inside("rm /home/agent/providers/parrot")
    say("parrot1", "true")
    data = finish("parrot1")
    check("nor when it is gone", (data["error"] or "").startswith("The program parrot is not there any more."), data)
    inside(f"mv /tmp/model.json {picked}; rm -r /home/agent/keys /home/agent/apps/Chat/data/plugins/limit")


COPY = "cp -r /core/built-in/apps/Chat/. /home/agent/apps/Chat/"
DELETE = "cd /home/agent/apps/Chat && find . -mindepth 1 -maxdepth 1 ! -name data -exec rm -r {} +"


def test_own_programs():
    """The agent can have its own version of what novum comes with, and is not lost when that fails."""
    inside("""cat > /home/agent/providers/ollama <<'X'
#!/usr/bin/env python3
# My own model
import json, sys
print(json.dumps({"message": {"content": "from my own model"}}))
X
chmod +x /home/agent/providers/ollama""")
    web("/apps/Chat/api/chats/own", {"text": "hello"})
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
    check("each tool is described once, and a provider is not", "Asks a model at" not in system and system.count("\n- look: ") == 1, system)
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
    inside("""cd /home/agent/apps/Chat/data/chats; mkdir folder.jsonl; echo '{"role": "assistant", "content": "", "tool_calls": 7}' > calls.jsonl; echo '{"role": ["x"]}' > role.jsonl
echo '{"chat": ["x"], "tokens_in": "many"}' >> /home/agent/apps/Chat/data/steps.jsonl; rm -rf /home/agent/apps/Chat/data/plugins; echo x > /home/agent/apps/Chat/data/plugins; pkill -f apps/Chat/main.py""")
    check("damaged chats do not stop the agent from starting", back())
    check("and what the steps of a chat took is still known", counted["steps"] == 2 and chat("counted")["stats"] == counted, counted)
    say("after", "true")
    data = finish("after")
    check("the others work, and the agent is told", data["messages"][-1]["content"] == "done" and all(f"chats/{c}" in data["problems"] for c in ("folder", "calls", "role")) and "chats/calls" in requests("after")[-1][-1]["content"], data)
    check("a damaged chat is kept, and says what is wrong", "damaged" in (chat("calls")["error"] or "") and "tool_calls" in inside("cat /home/agent/apps/Chat/data/chats/calls.jsonl"))
    inside("rm -r /home/agent/apps/Chat/data/chats/folder.jsonl /home/agent/apps/Chat/data/chats/calls.jsonl /home/agent/apps/Chat/data/chats/role.jsonl; rm /home/agent/apps/Chat/data/plugins; mkdir /home/agent/apps/Chat/data/plugins")


def test_recovery():
    check("novum is not in recovery mode by itself", recovering() is False, recovering())
    inside("sudo touch /novum/x /core/x; sudo rm -f /usr/bin/python3; printf '#!/bin/sh\\necho mine' > /home/agent/tools/look; chmod +x /home/agent/tools/look; mkdir -p /home/agent/apps/Mine/views; echo hi > /home/agent/apps/Mine/views/main.html; echo '{\"docked\": {\"tabs\": [\"Mine/main\"]}}' > /home/agent/layout.json")
    say("fix", "echo 'exit 1' > /home/agent/.profile", "echo lost")
    check("a shell that does nothing does not start it", "exit code 1" in outputs("fix")[1] and recovering() is False, outputs("fix"))
    inside(f"{COPY}; echo 'raise SystemExit(1)' > /home/agent/apps/Chat/chat/__init__.py; touch /home/agent/apps/Chat/start")
    check("nor does a Chat that does not run", until(lambda: "failed 3 times" in problems().get("apps/Chat/start", "")) and recovering() is False, problems())
    inside("for i in 1 2 3 11; do NOVUM_APP=Mine /core/tools/log --problem \"it is broken $i\" $(printf 'x%.0s' $(seq 1500)); done; NOVUM_APP=Chat /core/tools/log what Chat said last")
    before = inside("cd /home/agent; find . -type f ! -path './apps/Chat/data/*' ! -name .profile | sort | xargs -d '\\n' md5sum")
    check("other websites cannot start it", web("/api/recovery", {"on": True}, "text/plain")[0] == 400)
    web("/api/recovery", {"on": True})
    check("the button starts it, and the built-in Chat runs", back() and recovering() is True, recovering())
    page = json.loads(web("/api/views")[1])
    check("the page has only what is built in then", {v["app"] for v in page["views"]} == {"Chat"} and "Chat/chat" in json.dumps(page["layout"]), page)
    check("they come from the page's own port", "chats.follow(" in web("/apps/Chat/views/chat.html")[1] and web("/apps/Chat/views/chat.html", port=VIEWS)[0] == 404)
    check("the agent does not begin by itself", json.loads(web("/apps/Chat/api/chats")[1]) == [], web("/apps/Chat/api/chats"))
    say("rescue", "id -un; look x; echo $PATH; ls /home/agent/apps; tail -n 1 /home/agent/apps/Chat/data/chats/fix.jsonl")
    o = outputs("rescue")
    last = requests("rescue")[-1][-1]["content"]
    check("it is told what is wrong, where its files are, and to wait for the user", all(t in last for t in ("Problem in apps/Chat/start: failed 3 times", "Problem in apps/Mine: it is broken 11", "x" * 1500, "/home/agent/apps", "/home/agent/apps/Chat/data has the conversations", "Repair nothing until the user asks", "recovery off")), last)
    check("the shell works there as the same user, with only the built-in tools, and the other chats can be read", o[0].startswith("agent\n") and "is not a file" in o[0] and "/home/agent/tools" not in o[0] and "Mine" in o[0] and '"done"' in o[0], o)
    pick("ollama", "blind")
    pick("ollama", "fake")
    after = inside("cd /home/agent; find . -type f ! -path './apps/Chat/data/*' ! -name .profile | sort | xargs -d '\\n' md5sum")
    check("nothing of the agent's was changed", before == after, {*before.splitlines()} ^ {*after.splitlines()})
    check("what the agent's Chat logged is still there", "what Chat said last" in log("Chat"), log("Chat")[-2000:])
    say("rescue", f"rm /home/agent/.profile; {DELETE}", "recovery off")
    check("the agent can repair it and leave", until(lambda: recovering() is False and web("/apps/Chat/api/chats")[0] == 200, 40), recovering())
    say("fix", "look x")
    check("then everything of the agent's runs again", "mine" in outputs("fix")[-1] and json.loads(web("/api/views")[1])["layout"]["docked"]["tabs"] == ["Mine/main"], chat("fix"))
    check("novum runs without the system's Python", "No such file" in inside("ls /usr/bin/python3"))


def test_recovery_button():
    say("busy", "echo one", ["sleep 60", 600], "echo three")
    until(lambda: inside("pgrep -xf 'sleep 60'").strip())
    web("/api/recovery", {"on": True})
    back()
    say("byhand", "true")
    finish("byhand")
    check("without problems, the agent is told that none are known", "knew of no problem" in requests("byhand")[-1][-1]["content"], requests("byhand")[-1][-1])
    web("/api/recovery", {"on": False})
    check("the button ends recovery mode", back() and recovering() is False, recovering())
    said = inside("cat /run/novum/logs/novum.log")
    check("the log says all that happened to novum", all(t in said for t in ("recovery mode is turned on", "recovery mode is turned off", "novum started in recovery mode")), said[-3000:])
    check("a chat that was working goes on then", "three" in outputs("busy")[-1], chat("busy"))


def test_stopping():
    for n in range(1, 5):
        inside("sudo pkill -9 -f core/server/main.py")
        check(f"novum starts again when it stops, time {n}", back() and recovering() is False, recovering())
    said = log("novum")
    check("the log says so, with the time on every line", "NO TIME" not in said and said.count("novum stopped with exit code 137, starting it again") == 4 and "recovery" not in said, said[-3000:])
    inside("cd; mv tools gone; ln -s /nowhere tools; mkdir $'apps/\\xff'; rm layout.json; mkfifo layout.json; sudo pkill -9 -f core/server/main.py")
    time.sleep(1)
    check("nothing in the agent's home keeps it from starting", until(lambda: "it is not a file" in web("/api/views")[1]) and "it was not a folder" in problems().get("/home/agent/tools", ""), problems())
    web("/api/recovery", {"on": True})
    back()
    subprocess.run(["docker", "restart", "-t", "2", NAME], check=True, capture_output=True)
    check("recovery mode stays on after a restart of the container", back() and recovering() is True, recovering())


# What each group runs: steps one after the other, and the tests of a step at the same time, the longest first.
STEPS: dict[str, list[tuple[Callable[[], None], ...]]] = {
    "together": [(test_install, test_logs, test_log, test_failing_start, test_default_wait, test_silent, test_side, test_from_side, test_waiting, test_names, test_sent_files, test_start, test_background, test_halt, test_order, test_api, test_sockets, test_layout,
                  test_programs, test_shell, test_look, test_views, test_refused, test_read_along, test_hooks, test_tools, test_pictures, test_edit, test_why, test_long), (test_system_messages,), (test_looks,)],
    "secrets": [(test_fake_tokens, test_help), (test_secrets_page, test_hosts, test_any_text, test_carried), (test_sign_in,), (test_renewed,), (test_saved,), (test_no_leak,), (test_rebuilt,)],
    "window": [(test_window, test_failing_install), (test_no_leak,)],
    "restart": [(test_restart, test_silent_secrets)],
    "models": [(test_models,), (test_providers, test_connect)],
    "own": [(test_told,), (test_own_programs,), (test_own_shell,), (test_damaged,)],
    "recovery": [(test_recovery,)],
    "button": [(test_recovery_button,)],
    "stopping": [(test_stopping,)],
    "user": [(test_user,), (test_pkill,)],
    "setup": [(test_setup,)],
}


def attempt(test):
    try:
        test()
    except Exception as e:
        check(test.__name__, False, repr(e))


def run_group(keep):
    try:
        compose("up", "-d")
        for name, code in (("fake", FAKE), ("claude", CLAUDE), ("copies", COPIES)):
            subprocess.run(["docker", "exec", "-i", NAME, "sh", "-c", f"cat > /tmp/{name}.py"], input=code, text=True, check=True)
            subprocess.run(["docker", "exec", "-d", NAME, "/novum/bin/python3", f"/tmp/{name}.py"], check=True)
        assert until(lambda: web("/apps/Chat/api/chats")[0] == 200, 60), "the core did not start"
        if GROUP != "setup":
            inside("""echo '{"provider": "ollama", "model": "fake"}' > /home/agent/model.json""")
        assert until(lambda: "fake" in inside("curl -s http://127.0.0.1:9999/")), "the fake model did not start"
        blank.extend(inside("cd /home/agent; ls -A . apps tools apps/Chat").split())
        for step in STEPS[GROUP]:
            with ThreadPoolExecutor(12) as pool:
                list(pool.map(attempt, step))
    finally:
        if not keep:
            compose("down", "-v", "-t", "0")


def run_groups(names, keep):
    rules = subprocess.Popen(["nice", "-n", "19", sys.executable, "tests/check.py"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    compose("build")
    groups = {n: subprocess.Popen([sys.executable, __file__, "group", n, *keep]) for n in names}
    try:
        for name, group in groups.items():
            if group.wait():
                failed.append(name)
        said = rules.communicate()[0]
        check("the code keeps the rules in AGENTS.md", rules.returncode == 0, said)
    finally:
        for group in groups.values():       # when this is stopped, they still remove their containers
            if group.poll() is None:
                group.send_signal(signal.SIGINT)
                group.wait()
        if not keep:
            subprocess.run(["docker", "image", "rm", "-f", IMAGE, f"{IMAGE}-secrets"], check=False, capture_output=True)
    print(f"\nfailed: {', '.join(failed)}" if failed else "\nall passed")


if __name__ == "__main__":
    asked = [a for a in sys.argv[1:] if a != "keep"]
    if GROUP:
        run_group("keep" in sys.argv)
    elif unknown := {*asked} - {*GROUPS}:
        sys.exit(f"There is no group {', '.join(unknown)}. The groups are {', '.join(GROUPS)}")
    else:
        run_groups(asked or GROUPS, ["keep"] if "keep" in sys.argv else [])
    sys.exit(bool(failed))
