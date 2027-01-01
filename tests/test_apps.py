"""Tests apps: how they start and install what they need, their logs, APIs and programs."""
import json
import re
import socket
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from harness import (
    NAME,
    PORT,
    VIEWS,
    call,
    chat,
    check,
    inside,
    log,
    outputs,
    problems,
    requests,
    run_program,
    say,
    until,
    web,
)

APP = r'''#!/usr/bin/env python3
import http.server, json, os, socketserver, time
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/page"):
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); self.wfile.write(b"<script>top.x = 1</script>"); return
        if self.path == "/late":
            open("/tmp/asked", "w").close()
            left = not self.connection.recv(1); open("/tmp/left", "w").write(str(left)); return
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


def test_logs():
    long = "Long" * 50
    inside(f'''cd /home/agent/apps; mkdir -p Logs novum Logs-install {long}; printf '#!/bin/sh\\nread x < secret || exit 4\\n' > Logs/start
printf '#!/bin/sh\\necho needs of the app\\n' > Logs/install
printf '#!/bin/sh\\necho I am Logs-install; exec sleep 6666\\n' > Logs-install/start
printf '#!/bin/sh\\nseq 300000; echo the end; sleep 4; echo more; exec sleep 6666\\n' > novum/start
chmod +x Logs/* Logs-install/* novum/*''')
    subprocess.run(["docker", "exec", "-i", "-u", "agent", NAME, "sh", "-c", f"cat > /home/agent/apps/{long}/start; chmod +x /home/agent/apps/{long}/start"], input=APP, text=True, check=True)
    # Its install waits for those of test_install, which run at the same time, and only then is it started three times
    check("the log says when something broke", until(lambda: any("failed 3 times" in line and "cannot open secret" in line for line in novum_log("apps/Logs/start")), 40), novum_log("apps/Logs/start"))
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
    with socket.create_connection(("127.0.0.1", PORT), 10) as s:
        s.sendall(b"GET /apps/My%20api/api/late HTTP/1.1\r\nHost: x\r\n\r\n")
        until(lambda: inside("ls /tmp/asked") == "/tmp/asked\n")
    check("also before it answers", until(lambda: inside("cat /tmp/left") == "True", 5), inside("cat /tmp/left"))
    time.sleep(0.5)
    check("and that is no problem of the app", not novum_log("apps/My api/api"), novum_log("apps/My api/api"))
    check("an app without a start program has no API", call("none/api/x")[0] == 404 and call("nope/api/x")[0] == 404)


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
        check("the app notices when the view is gone", until(lambda: inside("[ -s /tmp/ended ] && cat /tmp/ended && rm /tmp/ended").startswith("b''"), 5))
    s, _ = upgrade("Live/api/socket", VIEWS, f"http://127.0.0.1:{VIEWS}")
    s.sendall(b"bye")
    check("and the view when the app ends it", s.recv(10) == b"")
    for origin in ("http://evil.test", "null", f"http://127.0.0.1:{PORT}"):
        check(f"a page from {origin} cannot open one", upgrade("Live/api/socket", VIEWS, origin)[1].split()[1] == b"403")
    check("an app that wants none answers as always", b" 201 " in upgrade("Live/api/x", VIEWS, f"http://127.0.0.1:{VIEWS}")[1])


def test_silent():
    inside("mkdir /home/agent/apps/silent; cd /home/agent/apps/silent; printf '#!/bin/sh\\nexec sleep 999\\n' > start; chmod +x start")
    until(lambda: inside("pgrep -xf 'sleep 999'").strip())
    check("an app that does not answer is reported", call("silent/api/x")[0] == 502 and "does not answer" in problems().get("apps/silent/api", ""), problems())
    inside("rm -r /home/agent/apps/silent")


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
    code, lines = run_program("/apps/P/show", ["a b", "$(id)", "; ls", "*", ""])
    out = "".join(line.get("out", "") for line in lines)
    check("a view's program runs in its folder, with its arguments as they are", code == 200 and out == "a b|$(id)|; ls|*||/home/agent/apps/P\n", lines)
    check("errors are kept apart, and the exit code comes last", {"err": "oops\n"} in lines and lines[-1] == {"code": 0}, lines)
    check("a failure gives the output and the exit code", run_program("/apps/P/bin/fail", [])[1] == [{"out": "partly\n"}, {"code": 3}])
    check("tools can be run too, also by a link", all(run_program(p, [])[1][0] == {"out": "from a tool\n"} for p in ("/apps/P/viewtool", "/apps/P/toollink")))
    check("a program that cannot start is a failure", all(run_program(p, [])[1][-1]["code"] not in (0, None) for p in ("/apps/P/strange", "/apps/P/nothing")), run_program("/apps/P/strange", []))
    no = ["/apps/P/link", "/apps/P/dirlink/id", "/apps/L/id", "/apps/P/..%2f..%2f..%2fusr%2fbin%2fid", "/apps/P/%2fusr%2fbin%2fid", "/apps/P/plain", "/apps/P/views/main.html", "/apps/P/.dot", "/apps/P/.hid/show", "/apps/P/bin", "/apps/P/none", "/apps/P/bin/../../../../usr/bin/id"]
    check("nothing else can be run", all(run_program(p, [])[0] == 404 for p in no), [(p, run_program(p, [])) for p in no])
    check("arguments must be a list of texts", all(run_program("/apps/P/show", a)[0] == 400 for a in ("a b", {"a": 1}, [1], [["a"]], ["a\0b"])))
    check("other websites cannot run programs", run_program("/apps/P/show", [], "text/plain")[0] == 400)
    check("and not on the page's port", web("/apps/P/show", [])[0] == 400 and web("/api/P/show", [], port=VIEWS)[0] == 400)
    req, began, times = urllib.request.Request(f"http://127.0.0.1:{VIEWS}/apps/P/slow", b"[]", {"Content-Type": "application/json"}), time.time(), []
    with urllib.request.urlopen(req, timeout=10) as r:
        for _ in r:
            times.append(time.time() - began)
    check("lines come while it runs", len(times) == 4 and times[-1] - times[0] > 0.8, times)
    began = time.time()
    check("something it leaves running does not hold it up", run_program("/apps/P/leaves", [])[1] == [{"out": "started\n"}, {"code": 0}] and time.time() - began < 3 and inside("pgrep -xf 'sleep 1717'").strip())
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
