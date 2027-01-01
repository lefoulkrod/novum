"""A novum in throwaway containers, and ways to use it from outside. test.py says how to run the tests."""
import http.client
import json
import os
import queue
import re
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from fakes import SERVICE

GROUP = sys.argv[2] if sys.argv[1:2] == ["group"] else ""       # this program starts itself once for each group
GROUPS = ("together", "secrets", "restart", "models", "own", "repair", "question", "broken", "no_answer", "stopping", "user", "window", "setup", "page")
IMAGE = "novum-test"        # not the one that the user's own novum runs on
NAME, PORT = f"novum-test-{GROUP}", 4150 + 20 * GROUPS.index(GROUP or "together")
VIEWS = PORT + 9
ENV = {**os.environ, "NOVUM_NAME": NAME, "NOVUM_PORT": str(PORT), "NOVUM_VIEWS": str(VIEWS), "NOVUM_IMAGE": IMAGE,
       "NOVUM_SIGN_IN": str(PORT + 10), "NOVUM_SECRETS": str(PORT + 11)}
QUIET = {"repair": "20", "question": "20", "broken": "10", "no_answer": "10"}        # shorter than for users, so that repairs are quicker
# Where the fake services are, for the config of each provider. The group setup starts without a model, and says itself where Ollama is
PLACES = {"anthropic": "http://127.0.0.1:9998", "openai": "http://127.0.0.1:9997/openai/v1", **({"ollama": "http://127.0.0.1:9999"} if GROUP != "setup" else {})}
AGENT = {"agent": {"environment": {"NOVUM_QUIET": QUIET[GROUP]} if GROUP in QUIET else {}}}
MORE = {"services": AGENT} if GROUP not in ("secrets", "window") else {"services": {
    **AGENT,
    "service": {"image": IMAGE, "container_name": f"{NAME}-service", "command": ["python3", "-c", SERVICE.replace("$", "$$")], "volumes": ["service:/service"],
                "networks": {"default": {"aliases": ["api.test", "other.test", "wrong.test"]}},
                "healthcheck": {"test": ["CMD", "curl", "-sk", "https://127.0.0.1/"], "interval": "1s", "retries": 30}},
    "secrets": {"environment": {"SSL_CERT_FILE": "/service/trusted.pem"}, "volumes": ["service:/service:ro"], "depends_on": {"service": {"condition": "service_healthy"}}}},
    "volumes": {"service": {}}}
failed: list[str] = []
blank: list[str] = []        # what a new agent has


def check(what, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"\n      {detail}"), flush=True)
    if not ok:
        failed.append(what)


def compose(*args):
    with tempfile.NamedTemporaryFile("w", suffix=".json") as more:
        json.dump(MORE, more)
        more.flush()
        subprocess.run(["docker", "compose", "-f", "compose.yaml", "-f", more.name, "-p", NAME, *args], env=ENV, check=True, capture_output=True)


# Runs what it is sent in the container, as the agent. To start it once is a lot faster than `docker exec` for each script.
RUNNER = r'''
import json, os, subprocess, sys
for line in sys.stdin:
    r = subprocess.run(["bash"], input=json.loads(line), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace",
                       user="agent", group="agent", extra_groups=[], env={**os.environ, "HOME": "/home/agent"})
    print(json.dumps(r.stdout + r.stderr), flush=True)
'''
runners: queue.SimpleQueue[subprocess.Popen[str]] = queue.SimpleQueue()       # those that have nothing to do


def inside(script):
    try:
        while (runner := runners.get_nowait()).poll() is not None:      # it ended with the container
            pass
    except queue.Empty:
        runner = subprocess.Popen(["docker", "exec", "-i", NAME, "/novum/bin/python3", "-c", RUNNER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert runner.stdin and runner.stdout
    print(json.dumps(script), file=runner.stdin, flush=True)
    said = json.loads(runner.stdout.readline())
    runners.put(runner)
    return said


def secrets(*args, answers=""):
    """Run a command of Secrets, as the user does in the terminal."""
    r = subprocess.run(["docker", "exec", "-i", f"{NAME}-secrets", "/secrets", *args], input=answers, capture_output=True, text=True, check=False)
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
        except (OSError, ValueError, http.client.HTTPException):
            pass
        time.sleep(0.05)
    return None


def problems():
    """What is wrong now, as the core writes it down."""
    return by_place(json.loads(inside("cat /run/novum/problems.json")))


def connecting(*args):
    """What the view of Model providers runs."""
    return json.loads(inside(shlex.join(["/core/built-in/apps/Providers/providers", *args])))


def by_place(found):
    """What each thing has wrong. Chat says itself what it is that is wrong, such as plugins/x/before."""
    return dict(p["problem"].split(": ", 1) if p["in"] == "apps/Chat" else (p["in"], p["problem"]) for p in found)


def chat(cid):
    found = json.loads(web(f"/apps/Chat/api/chats/{cid}")[1])
    return {**found, "problems": by_place(found["problems"])}


def say(cid, *commands):
    send(cid, json.dumps(commands))


def send(cid, text, **more):
    """A message from the user."""
    return web(f"/apps/Chat/api/chats/{cid}", {"role": "user", "content": text, **more})[0]


def finish(cid, wait=40):
    until(lambda: not chat(cid)["running"], wait)
    return chat(cid)


def outputs(cid):
    return [m["content"] for m in finish(cid)["messages"] if m["role"] == "tool"]


def requests(cid):
    """What the model was sent in this chat."""
    return [r for r in map(json.loads, inside("cat /tmp/requests.jsonl").splitlines()) if f"/chats/{cid}.jsonl" in r[0]["content"]]


def call(path, method="GET", body=None, port=PORT, **headers):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/apps/{path}", body, headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read().decode(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, "", e.headers


def log(name):
    """A log without the times. A line that has none stays as it is, with a mark."""
    return "".join(line[20:] if re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d ", line) else f"NO TIME: {line}" for line in inside(f"cat '/run/novum/logs/{name}.log'").splitlines(True))


def run_program(path, args, kind="application/json"):
    """Run a program the way a view does. Gives the status, and each line of the answer."""
    status, text = web(path, args, kind, VIEWS)
    return status, [json.loads(line) for line in text.splitlines()]


def back():
    """Wait until novum and the chat answer, after a restart."""
    time.sleep(1.5)
    return until(lambda: web("/apps/Chat/api/chats")[0] == 200, 40)
