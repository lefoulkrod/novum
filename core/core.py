"""The core of novum: a loop that gives a model a shell, and a chat page. The agent cannot change it, but it can
add tools, views, startup programs and plugins, which are files in /root. None of them can break the loop."""
import base64, json, mimetypes, os, re, signal, subprocess, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

HOME, CORE = Path("/root"), Path(__file__).resolve().parent
CHATS, OUTPUT, LOG = HOME / "chats", HOME / "output", HOME / "steps.jsonl"
TOOLS, VIEWS, STARTUP, PLUGINS = HOME / "tools", HOME / "views", HOME / "startup", HOME / "plugins"
PIDS = Path("/run/novum")
OLLAMA, MODEL = os.environ["OLLAMA_URL"], os.environ["MODEL"]
WAIT = 120          # seconds before a command is left running in the background
HOOK_WAIT = 10      # seconds a plugin's before or after may take
SHOW = 20_000       # characters of output the model sees
PICTURES = 10       # how many of the latest pictures are sent to the model
ABOUT = 300         # characters of a tool's description the model sees
MOST_TOOLS = 100    # how many tools are described

SHELL = [{"type": "function", "function": {
    "name": "shell",
    "description": f"Run a bash command as root. Each call is a new shell in /root. A command still running "
                   f"after {WAIT} seconds keeps running, and you get its pid and output file.",
    "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]},
}}]

lock = threading.Lock()
turns = {}          # chat id -> {"stop": bool, "proc": Popen}, for chats that are working
errors = {}         # chat id -> text of the last failure
problems = {}       # "plugins/name/script" or "startup/name" -> what went wrong
used = {}           # chat id -> tokens in its last step


# ---- chats: the files are the truth, nothing is kept in memory ----

def chat_file(cid):
    return CHATS / f"{cid}.jsonl"


def waiting_file(cid):      # messages the user sent that the agent has not read yet
    return CHATS / f"{cid}.waiting"


def read(path, key="role"):
    """The lines of a file that are JSON objects with this key."""
    messages = []
    for line in path.read_text(errors="replace").splitlines() if path.exists() else []:
        try:
            m = json.loads(line)
            if isinstance(m, dict) and key in m:
                messages.append(m)
        except ValueError:
            pass    # a line the agent broke while editing is skipped
    return messages


def append(path, message):
    text = path.read_text(errors="replace") if path.exists() else ""
    with path.open("a") as f:
        f.write(("\n" if text and not text.endswith("\n") else "") + json.dumps(message) + "\n")


def make_folders():
    for d in (CHATS, OUTPUT, TOOLS, VIEWS, STARTUP, PLUGINS, PIDS):
        d.mkdir(parents=True, exist_ok=True)


# ---- tools: programs in /root/tools. The model is told what each one is for, and runs it in the shell ----

def about(file):
    """The first comment in a program."""
    with file.open("rb") as f:
        lines = f.read(2000).decode(errors="replace").splitlines()
    opened = False      # a comment that began on a line of its own
    for line in map(str.strip, lines):
        if not line or line.startswith("#!") or "coding:" in line:
            continue
        mark = re.match(r"#+|//+|/\*+|\"{3}|'{3}|--|;+", line)
        if not mark and not opened:
            break
        text = re.sub(r"(\"{3}|'{3}|\*/)$", "", line[mark.end():] if mark else line).strip()
        if text:
            return text[:ABOUT] + ("…" if len(text) > ABOUT else "")
        opened = True
    return "(no description, its first comment should say what it does)"


def tools():
    lines = []
    for f in sorted(TOOLS.glob("[!.]*")):
        try:
            if f.is_file():
                lines.append(f"- {f.name}: {about(f)}" + ("" if os.access(f, os.X_OK) else " (cannot run, it is not executable)"))
        except OSError:
            pass
    if len(lines) > MOST_TOOLS:
        lines[MOST_TOOLS:] = [f"- and {len(lines) - MOST_TOOLS} more in {TOOLS}"]
    return "\n".join(["Your tools. Run them in the shell:", *lines]) if lines else ""


# ---- views: folders in /root/views. Each is a tab in the chat page ----

def views():
    found = []
    for d in sorted(VIEWS.glob("[!.]*")):
        try:
            if not d.is_dir():
                continue
            url, files = None, [d / "index.html"]
            if (d / "url").is_file():
                url, files = (d / "url").read_text(errors="replace").strip(), [d / "url"]
            else:
                files += [f for f in d.iterdir() if f.suffix in (".js", ".css")]
            wrong = None
            if url is not None and not re.match(r"https?://\S+$", url):
                wrong = "the file url must hold one address that starts with http"
            elif not files[0].is_file():
                wrong = "it needs an index.html, or a file called url"
            found.append({"name": d.name, "url": url, "problem": wrong,
                          "changed": 0 if wrong else max(f.stat().st_mtime for f in files if f.exists())})
        except OSError:
            pass
    return found


# ---- plugins: scripts in /root/plugins that run around each step ----

def plugins(name):
    """Every plugin that has this file."""
    return [p / name for p in sorted(PLUGINS.glob("[!.]*")) if (p / name).is_file()]


def kill(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def tail(path, n=800):
    return path.read_text(errors="replace")[-n:].strip() if path.exists() else ""


def hooks(name, cid):
    """Run a script in every plugin that has it. Returns what they printed."""
    said = []
    for script in plugins(name):
        key, out, err = f"plugins/{script.parent.name}/{name}", PIDS / f"{cid}.out", PIDS / f"{cid}.err"
        env = {**os.environ, "CHAT_ID": cid, "CHAT_FILE": str(chat_file(cid)), "TOKENS_USED": str(used.get(cid, 0)),
               "TOKENS_LIMIT": str(model().get("limit", 0))}
        try:
            with out.open("wb") as o, err.open("wb") as e:
                proc = subprocess.Popen([script], cwd=script.parent, env=env, stdin=subprocess.DEVNULL,
                                        stdout=o, stderr=e, start_new_session=True)
            code = proc.wait(HOOK_WAIT)
            wrong = f"exit code {code}: {tail(err)}" if code else None
        except subprocess.TimeoutExpired:
            kill(proc)
            wrong = f"stopped, it took more than {HOOK_WAIT} seconds"
        except OSError as e:
            wrong = str(e)
        if wrong:
            problems[key] = wrong
        else:
            problems.pop(key, None)
            said.append(out.read_text(errors="replace")[:SHOW].strip())
    return [s for s in said if s]


# ---- startup: programs in /root/startup are kept running ----

def services():
    running = {}    # name -> {"proc", "version", "fails", "next"}
    for f in PIDS.glob("*.pid"):    # left over from before the core restarted
        try:
            if f"NOVUM_STARTUP={f.stem}\0" in Path(f"/proc/{f.read_text()}/environ").read_text():
                os.killpg(int(f.read_text()), signal.SIGKILL)
        except (OSError, ValueError):
            pass
        f.unlink()
    while True:
        found = {f.name: f for f in STARTUP.glob("[!.]*") if f.is_file() and f.suffix != ".log"}
        for name in [n for n in running if n not in found]:
            s = running.pop(name)
            problems.pop(f"startup/{name}", None)
            if s["proc"]:
                kill(s["proc"])
                s["proc"].wait()
        for name, script in found.items():
            try:
                keep_running(name, script, running.setdefault(name, {"proc": None, "version": 0, "fails": 0, "next": 0}))
            except OSError as e:
                problems[f"startup/{name}"] = str(e)
        time.sleep(1)


def keep_running(name, script, s):
    key, log, version, now = f"startup/{name}", STARTUP / f"{name}.log", script.stat().st_ctime, time.time()
    if version != s["version"]:         # new or changed
        if 0 <= now - version < 2:         # it may still be being written
            return
        if s["proc"]:
            kill(s["proc"])
            s["proc"].wait()
        log.unlink(missing_ok=True)
        problems.pop(key, None)
        s.update(proc=None, version=version, fails=0, next=0)
    elif s["proc"]:
        code = s["proc"].poll()
        if code is None:
            if now - s["began"] > 60:   # it has settled
                s["fails"] = 0
                problems.pop(key, None)
            return
        s["proc"] = None
        if code == 0:
            s["next"] = float("inf")
            problems.pop(key, None)
        else:
            s["fails"] += 1
            s["next"] = now + min(60, 2 ** s["fails"])
            problems[key] = f"ended {s['fails']} times, last with exit code {code}: {tail(log)}"
    if now >= s["next"]:
        s["next"] = now + 60            # if it cannot even be started, try again in a minute
        with log.open("ab") as f:
            s["proc"] = subprocess.Popen([script], cwd=HOME, env={**os.environ, "NOVUM_STARTUP": name},
                                         stdin=subprocess.DEVNULL, stdout=f, stderr=f, start_new_session=True)
        s["began"] = now
        (PIDS / f"{name}.pid").write_text(str(s["proc"].pid))


# ---- the model ----

def post(path, body, wait):
    req = urllib.request.Request(OLLAMA + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=wait) as r:
        return json.load(r)


def model(known={}):
    """What the model can do: the most tokens it takes, and whether it sees pictures."""
    if not known:
        try:
            info = post("/api/show", {"model": MODEL}, 10)
            known["limit"] = next((v for k, v in info.get("model_info", {}).items() if k.endswith(".context_length")), 0)
            known["sees"] = "vision" in info.get("capabilities", [])
        except (OSError, ValueError):
            pass
    return known


def with_pictures(messages):
    """Messages hold the paths of pictures. Load the latest ones for the model."""
    left = PICTURES if model().get("sees", True) else 0
    out = []
    for m in reversed(messages):
        m = dict(m)
        paths, data = m.pop("images", None) or [], []
        for p in map(str, paths if isinstance(paths, list) else [paths]):
            if left > 0 and p.startswith("/") and Path(p).is_file():
                data.append(base64.b64encode(Path(p).read_bytes()).decode())
                left -= 1
            else:
                m["content"] = f"{m.get('content') or ''}\n[picture not shown: {p}]"
        if data:
            m["images"] = data
        out.append(m)
    return out[::-1]


class Refused(Exception):
    pass


def ask(cid):
    make_folders()
    said = hooks("before", cid)     # first, because it may edit the chat
    core = f"{(CORE / 'prompt.md').read_text().strip()}\n\nThis chat is {chat_file(cid)}."
    system = "\n\n".join(t for t in [core, tools(), *(p.read_text(errors="replace").strip() for p in plugins("prompt.md"))] if t)
    said += [f"Problem in {k}: {v}" for k, v in list(problems.items())]
    said += [f"Problem in views/{v['name']}: {v['problem']}" for v in views() if v["problem"]]
    history = with_pictures(read(chat_file(cid)))
    # What plugins say goes last, so that the model's cache of everything above it still works.
    extra = [{"role": "system", "content": "\n\n".join(said)}] if said else []
    try:
        message = send(cid, [{"role": "system", "content": system}, *history, *extra])
        problems.pop("the last step", None)
        return message
    except Refused as e:
        if system == core and not extra:
            raise
        # Something the agent made may be the cause. Without it, the agent can still work and repair it.
        problems["the last step"] = f"it only worked without your plugins and tool list, because with them the {e}"
        note = f"Your plugins and tool list were left out of this step, because with them the {e}\nFind what is wrong and repair it."
        try:
            return send(cid, [{"role": "system", "content": core}, *history, {"role": "system", "content": note}])
        except Refused:
            problems.pop("the last step", None)     # they were not the cause
            raise


def send(cid, messages):
    for attempt in range(4):
        try:
            start = time.time()
            reply = post("/api/chat", {"model": MODEL, "stream": False, "tools": SHELL, "messages": messages}, 900)
            used[cid] = reply.get("prompt_eval_count", 0) + reply.get("eval_count", 0)
            append(LOG, {"chat": cid, "time": start, "seconds": round(time.time() - start, 1),
                         "tokens_in": reply.get("prompt_eval_count", 0), "tokens_out": reply.get("eval_count", 0)})
            return reply["message"]
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:1000]
            if e.code not in (429, 500, 502, 503) or attempt == 3:
                raise Refused(f"model returned {e.code}: {detail}")
        except OSError:
            if attempt == 3:
                raise
        time.sleep(5 * 2 ** attempt)


# ---- the loop ----

def shell(cid, command):
    job = OUTPUT / str(time.time_ns())
    script, out, codes = (job.with_suffix(s) for s in (".sh", ".txt", ".codes"))
    # The command goes in a file, so that `pkill -f` and `pgrep -f` do not match the shell that runs them.
    script.write_text(f"PATH={TOOLS}:$PATH\ntrap 'echo \"${{PIPESTATUS[*]}}\" > {codes}' EXIT\n{command}\n")
    with out.open("wb") as f:
        proc = subprocess.Popen(["/bin/bash", "-l", script], cwd=HOME, stdin=subprocess.DEVNULL, stdout=f,
                                stderr=subprocess.STDOUT, start_new_session=True,
                                env={**os.environ, "NOVUM_JOB": job.name})
    turns[cid]["proc"] = proc
    try:
        code = proc.wait(WAIT)
        status = f"exit code {code}"
        parts = tail(codes).split()     # a failure earlier in a pipe is easy to miss
        if parts and parts[-1] == str(code) and any(p not in ("0", "141") for p in parts[:-1]):
            status += f", but parts of the pipe ended with {' | '.join(parts)}"
        script.unlink()
    except subprocess.TimeoutExpired:
        status = f"still running, pid {proc.pid}, output in {out}"
    turns[cid]["proc"] = None
    codes.unlink(missing_ok=True)
    text = out.read_text(errors="replace")
    if len(text) > SHOW:
        text = f"{text[:SHOW // 2]}\n[... middle cut, full output in {out} ...]\n{text[-SHOW // 2:]}"
    return {"role": "tool", "tool_name": "shell", "content": f"{text}\n[{status}]".strip()}


def step(cid, turn):
    message = ask(cid)
    append(chat_file(cid), message)
    for call in message.get("tool_calls") or []:
        args = call["function"].get("arguments") or {}
        if turn["stop"]:
            result = {"role": "tool", "tool_name": "shell", "content": "[the user pressed stop, this was not run]"}
        elif call["function"]["name"] != "shell" or not isinstance(args.get("command"), str):
            result = {"role": "tool", "tool_name": "shell", "content": "[not run: the only tool is shell, with a command]"}
        else:
            result = shell(cid, args["command"])
        append(chat_file(cid), result)
    hooks("after", cid)


def run(cid):
    """Keep going until the model answers without using the shell."""
    turn, chat, waiting = turns[cid], chat_file(cid), waiting_file(cid)
    try:
        while True:
            with lock:
                for m in read(waiting):
                    append(chat, m)
                waiting.unlink(missing_ok=True)
                history = read(chat)
                unanswered = history and history[-1]["role"] != "assistant"
                if turn["stop"] or not unanswered:
                    if unanswered:      # mark the end, so a restart does not carry on with it
                        append(chat, {"role": "assistant", "content": "[stopped by the user]"})
                    del turns[cid]
                    return
            step(cid, turn)
    except Exception as e:
        with lock:
            errors[cid] = f"{type(e).__name__}: {e}"
            turns.pop(cid, None)


def start(cid, message=None):
    with lock:
        errors.pop(cid, None)
        if message:
            append(waiting_file(cid), message)
        if cid in turns:
            return
        turns[cid] = {"stop": False, "proc": None}
    threading.Thread(target=run, args=(cid,), daemon=True).start()


def resume():
    """Carry on with chats that a restart cut off. Commands are not run twice."""
    for cid in {p.stem for ext in ("jsonl", "waiting") for p in CHATS.glob(f"*.{ext}")}:
        history, answered = read(chat_file(cid)), 0
        while answered < len(history) and history[-1 - answered]["role"] == "tool":
            answered += 1
        last = history[-1 - answered] if answered < len(history) else {}
        for _ in (last.get("tool_calls") or [])[answered:]:
            append(chat_file(cid), {"role": "tool", "tool_name": "shell",
                                    "content": "[the core restarted while this command was running, its result is unknown]"})
        if last.get("tool_calls") or last.get("role") == "user" or waiting_file(cid).exists():
            start(cid)


# ---- the chat page ----

def stats(cid):
    total = {"steps": 0, "tokens_in": 0, "tokens_out": 0, "seconds": 0}
    for row in read(LOG, "chat"):
        if row.get("chat") == cid:
            total["steps"] += 1
            for k in ("tokens_in", "tokens_out", "seconds"):
                total[k] = round(total[k] + row.get(k, 0), 1)
    return total


def chats():
    ids = {p.stem: p.stat().st_mtime for ext in ("waiting", "jsonl") for p in CHATS.glob(f"*.{ext}")}
    rows = []
    for cid in sorted(ids, key=ids.get, reverse=True):
        first = next((str(m.get("content")) for m in read(chat_file(cid)) + read(waiting_file(cid)) if m["role"] == "user"), cid)
        rows.append({"id": cid, "title": first[:60], "running": cid in turns})
    return rows


class Web(BaseHTTPRequestHandler):
    def send(self, body, kind="application/json", code=200):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def send_file(self, base, name):
        path = (base / name).resolve()
        if not path.is_relative_to(base.resolve()) or not path.is_file():
            return self.send({"error": "not found"}, code=404)
        self.send(path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream")

    def do_GET(self):
        path = unquote(self.path.partition("?")[0])
        parts = path.strip("/").split("/")
        if path == "/":
            self.send((CORE / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif path == "/api/views":
            self.send(views())
        elif path == "/api/chats":
            self.send(chats())
        elif re.fullmatch(r"/api/chats/[\w-]+", path):
            cid = parts[2]
            self.send({"messages": read(chat_file(cid)), "waiting": read(waiting_file(cid)), "running": cid in turns,
                       "error": errors.get(cid), "stats": stats(cid), "problems": dict(problems)})
        elif picture := re.fullmatch(r"/api/chats/([\w-]+)/pictures/(\d+)/(\d+)", path):
            try:    # only pictures that a chat mentions
                file = Path(read(chat_file(picture[1]))[int(picture[2])]["images"][int(picture[3])])
            except (LookupError, TypeError):
                file = Path("/")
            self.send_file(file.parent, file.name)
        else:
            self.send({"error": "not found"}, code=404)

    def do_POST(self):
        chat = re.fullmatch(r"/api/chats/([\w-]+)(/stop)?", self.path)
        # Requiring JSON stops other websites from posting here through the user's browser.
        if not chat or self.headers.get("Content-Type") != "application/json":
            return self.send({"error": "bad request"}, code=400)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        cid = chat[1]
        if chat[2]:
            turn = turns.get(cid)
            if turn:
                turn["stop"] = True
                if turn["proc"]:
                    kill(turn["proc"])
        else:
            start(cid, {"role": "user", "content": str(body["text"])})
        self.send({"ok": True})

    def log_message(self, *args):
        pass


class Views(Web):
    """The views, on a port of their own. To a browser that is another website, so a view cannot touch the chat page."""
    def do_GET(self):
        path = unquote(self.path.partition("?")[0])
        view = re.fullmatch(r"/([^./][^/]*)/(.*)", path, re.S)
        if path == "/novum.js":
            self.send_file(CORE, "novum.js")
        elif view:
            self.send_file(VIEWS / view[1], view[2] or "index.html")
        else:
            self.send({"error": "not found"}, code=404)

    def do_POST(self):
        """Save a data file: /<view>/<name>.json"""
        m = re.fullmatch(r"/([^./][^/]*)/([\w-][\w.-]*\.json)", unquote(self.path))
        if not m or not (VIEWS / m[1]).is_dir() or self.headers.get("Content-Type") != "application/json":
            return self.send({"error": "bad request"}, code=400)
        value, file = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)))), VIEWS / m[1] / m[2]
        new = file.with_name(f".{file.name}.{time.time_ns()}")      # so that nobody reads half a file
        new.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
        new.replace(file)
        self.send({"ok": True})


if __name__ == "__main__":
    make_folders()
    os.environ["PATH"] = f"{TOOLS}:{os.environ['PATH']}"
    for row in read(LOG, "chat"):
        used[row["chat"]] = row.get("tokens_in", 0) + row.get("tokens_out", 0)
    server = ThreadingHTTPServer(("0.0.0.0", 4100), Web)
    threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 4109), Views).serve_forever, daemon=True).start()
    threading.Thread(target=services, daemon=True).start()
    resume()
    print("chat is on port 4100", flush=True)
    server.serve_forever()
