"""Does the agent get faster at a kind of job once it has done one like it? Runs three blank agents side by side.

  ./dev run python3 compare.py        run it
  ./dev run python3 compare.py clean  delete the test containers and their data
"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request

HOW = " Use a real browser running on your computer, type and click like a person would, and read the page through the accessibility tree. If the site refuses to let you in, stop and tell me."
JOBS = {
    "wikipedia": "Go to https://en.wikipedia.org, search for Ada Lovelace in the search box, open the article and tell me its first sentence." + HOW,
    "books": "Go to https://books.toscrape.com, click the Travel category, open the first book and tell me its title, price and how many are in stock." + HOW,
}
RUNS = [  # name, port, jobs in order, delete everything but installed software between jobs
    ("novum-a", 4120, ["wikipedia", "books"], False),
    ("novum-b", 4130, ["books", "wikipedia"], False),
    ("novum-c", 4140, ["wikipedia", "books"], True),
]
LIMIT = 600


def compose(name, port, *args):
    env = {**os.environ, "NOVUM_NAME": name, "NOVUM_PORT": str(port), "NOVUM_VIEWS": str(port + 9), "NOVUM_SIGN_IN": str(port + 100)}
    subprocess.run(["docker", "compose", "-f", "compose.yaml", "-p", name, *args], env=env, check=True, capture_output=True)


def api(port, path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/apps/Chat/api/chats{path}", json.dumps(body).encode() if body else None,
                                 {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=10))


def wait(port):
    while True:
        try:
            api(port, "")
            break
        except OSError:
            time.sleep(0.5)


def run(name, port, jobs, wipe):
    compose(name, port, "up", "-d")
    wait(port)
    for n, job in enumerate(jobs, 1):
        start = time.time()
        api(port, f"/{n}-{job}", {"text": JOBS[job]})
        while (data := api(port, f"/{n}-{job}"))["running"] and time.time() - start < LIMIT:
            time.sleep(1)
        s, last = data["stats"], data["messages"][-1]
        end = "TIMED OUT" if data["running"] else data["error"] or last.get("content", "")
        kept = subprocess.run(["docker", "exec", name, "ls", "/home/agent", "/home/agent/tools", "/home/agent/apps/Chat/plugins"], capture_output=True, text=True).stdout.split()
        print(f"{name} job {n} {job}: {s['steps']} steps, {s['tokens_in']} in, {s['tokens_out']} out, "
              f"{time.time() - start:.0f}s, kept {kept}\n    {end[:500]!r}", flush=True)
        if wipe and n == 1:
            subprocess.run(["docker", "exec", name, "sh", "-c", "rm -rf /home/agent/* /home/agent/.originals.json /tmp/*"], check=True)
            subprocess.run(["docker", "restart", name], check=True, capture_output=True)      # novum copies its originals again
            wait(port)
            print(f"{name}: notes, scripts and chats deleted", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["clean"]:
        for name, port, *_ in RUNS:
            compose(name, port, "down", "-v")
    else:
        compose("novum-a", 4120, "build")
        threads = [threading.Thread(target=run, args=r) for r in RUNS]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
