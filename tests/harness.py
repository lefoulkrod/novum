"""A novum in throwaway containers, and ways to use it from outside. test.py says how to run the tests."""
import http.client
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

import playwright.sync_api
from fakes import SERVICE

GROUP = sys.argv[2] if sys.argv[1:2] == ["group"] else ""       # this program starts itself once for each group
GROUPS = ("together", "secrets", "restart", "models", "own", "repair", "broken", "stopping", "user", "window", "setup")
IMAGE = "novum-test"        # not the one that the user's own novum runs on
NAME, PORT = f"novum-test-{GROUP}", 4150 + 20 * GROUPS.index(GROUP or "together")
VIEWS = PORT + 9
ENV = {**os.environ, "NOVUM_NAME": NAME, "NOVUM_PORT": str(PORT), "NOVUM_VIEWS": str(VIEWS), "NOVUM_IMAGE": IMAGE,
       "NOVUM_SIGN_IN": str(PORT + 10), "NOVUM_SECRETS": str(PORT + 11)}
# Where the fake services are. The group setup starts without a model, and says itself where Ollama is
AGENT = {"agent": {"environment": {"ANTHROPIC_BASE_URL": "http://127.0.0.1:9998", "OPENAI_BASE_URL": "http://127.0.0.1:9997/openai/v1",
                                   **({"OLLAMA_URL": "http://127.0.0.1:9999"} if GROUP != "setup" else {}),
                                   **({"NOVUM_QUIET": "10"} if GROUP == "broken" else {"NOVUM_QUIET": "20"} if GROUP == "repair" else {})}}}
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


def go(page, url):
    """The other groups start and stop containers meanwhile. The browser takes that for another network, and gives up what it is loading."""
    for _ in range(10):
        try:
            return page.goto(url)
        except playwright.sync_api.Error as e:
            if not re.search("ERR_NETWORK_CHANGED|chrome-error:", str(e)):      # the second is its page about that, which can come late
                raise
            time.sleep(0.2)
    return page.goto(url)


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


def by_place(found):
    """What each thing has wrong. Chat says itself what it is that is wrong, such as plugins/x/before."""
    return dict(p["problem"].split(": ", 1) if p["in"] == "apps/Chat" else (p["in"], p["problem"]) for p in found)


def chat(cid):
    found = json.loads(web(f"/apps/Chat/api/chats/{cid}")[1])
    return {**found, "problems": by_place(found["problems"])}


def say(cid, *commands):
    web(f"/apps/Chat/api/chats/{cid}", {"text": json.dumps(commands)})


def finish(cid, wait=40):
    until(lambda: not chat(cid)["running"], wait)
    return chat(cid)


def outputs(cid):
    return [m["content"] for m in finish(cid)["messages"] if m["role"] == "tool"]


def requests(cid):
    """What the model was sent in this chat."""
    return [r for r in map(json.loads, inside("cat /tmp/requests.jsonl").splitlines()) if f"/chats/{cid}.jsonl" in r[0]["content"]]
