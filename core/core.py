"""The core of novum: a loop that gives a model a shell, and a chat page. The agent cannot change it, but it can
add tools, views, startup programs and plugins, which are files in /root. None of them can break the loop."""
import base64, json, mimetypes, os, re, select, signal, socket, subprocess, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

HOME, CORE = Path("/root"), Path(__file__).resolve().parent
CHATS, OUTPUT, LOG = HOME / "chats", HOME / "output", HOME / "steps.jsonl"
TOOLS, VIEWS, STARTUP, PLUGINS = HOME / "tools", HOME / "views", HOME / "startup", HOME / "plugins"
OWN_VIEWS, LAYOUT = CORE / "views", HOME / "layout.json"    # the core's own views, and where all views are on the page
STYLE = HOME / "style.css"      # how the page looks, if the agent wants that different
PIDS = Path("/run/novum")
OLLAMA, MODEL = os.environ["OLLAMA_URL"], os.environ["MODEL"]
WAIT = 10           # seconds before a command is left running in the background, unless the agent picks another number
HOOK_WAIT = 10      # seconds a plugin's before or after may take
SHOW = 20_000       # characters of output the model sees
PICTURES = 10       # how many of the latest pictures are sent to the model
ABOUT = 300         # characters of a tool's description the model sees
MOST_TOOLS = 100    # how many tools are described
STOPPED = "[stopped by the user]"

SHELL = [{"type": "function", "function": {
    "name": "shell",
    "description": f"Run a bash command as root. Each call is a new shell in /root. If a command takes longer "
                   f"than wait, it goes on in the background, and you get its pid and output file. You get a message when it "
                   f"ends, even after you have answered the user, so do not keep checking on it.",
    "parameters": {"type": "object", "required": ["command"], "properties": {
        "command": {"type": "string"},
        "wait": {"type": "number", "description": f"Seconds to wait for it. {WAIT} if left out. Use 0 for something that "
                                                  f"keeps running, and more when you can do nothing until it is done."}}},
}}]

lock = threading.Lock()
turns = {}          # chat id -> {"stop": bool, "hurry": the user sent a message, "proc": Popen}, for chats that are working
errors = {}         # chat id -> text of the last failure
problems = {}       # "plugins/name/script" or "startup/name" -> what went wrong
used = {}           # chat id -> tokens in its last step
layout_lock = threading.Lock()
put_aside = {}      # file -> where the last reset moved it
news = []           # what the agent is told at its next step


# ---- chats: the files are the truth, nothing is kept in memory ----

def chat_file(cid):
    return CHATS / f"{cid}.jsonl"


def waiting_file(cid):      # messages the agent has not read yet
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


# ---- views: folders in /root/views. Each is a tab or a window in the page ----

def views():
    found = [{"name": d.name, "own": True, "url": None, "problem": None, "changed": changed(d)} for d in sorted(OWN_VIEWS.iterdir())]
    taken = {v["name"] for v in found} | {"api"}
    for d in sorted(VIEWS.glob("[!.]*")):
        try:
            if not d.is_dir():
                continue
            url, wrong = None, None
            if d.name in taken:
                wrong = "the core uses this name, pick another"
            elif (d / "url").is_file():
                url = (d / "url").read_text(errors="replace").strip()
                if not re.match(r"https?://\S+$", url):
                    wrong = "the file url must hold one address that starts with http"
            elif not (d / "index.html").is_file():
                wrong = "it needs an index.html, or a file called url"
            found.append({"name": d.name, "own": False, "url": url, "problem": wrong, "changed": changed(d)})
        except OSError:
            pass
    return found


def changed(folder):
    """When a view's pages and programs last changed. Other files do not count. They can be data, which a view follows
    itself, or something its own program writes, and loading the view again for that could go on forever."""
    last = 0
    for at, folders, files in os.walk(folder):
        folders[:] = [f for f in folders if f[0] not in "._" and f != "node_modules"]
        for f in files:
            if f[0] != ".":
                try:
                    info = os.stat(os.path.join(at, f))
                    if f == "url" or info.st_mode & 0o111 or f.endswith((".html", ".js", ".mjs", ".css", ".py", ".sh")):
                        last = max(last, info.st_mtime_ns)
                except OSError:
                    pass
    return str(last)


def program(view, name):
    """The file of a program that a view may run: one in its own folder or in /root/tools. Links to other places do not count."""
    folder, tools_folder = (VIEWS / view).resolve(), TOOLS.resolve()
    if folder.parent != VIEWS.resolve() or not folder.is_dir() or any(p[:1] in ("", ".") for p in name.split("/")):
        return None
    for base in (folder, tools_folder):
        file = (base / name).resolve()
        if file.is_file() and os.access(file, os.X_OK) and (file.is_relative_to(folder) or file.is_relative_to(tools_folder)):
            return file
    return None


# ---- the layout: where each view is on the page. The user changes it by dragging, the agent by editing the file ----

def first_layout():
    """The chat and its history. The agent's views are closed, not deleted."""
    return {"docked": {"row": [{"tabs": ["History"], "size": 1}, {"tabs": ["Chat"], "size": 4}]}, "windows": [],
            "closed": [v["name"] for v in views() if not v["own"]]}


def layout():
    """The layout, which version of the file it is, and what is wrong with the file. The page skips parts it does not understand."""
    try:
        version = str(LAYOUT.stat().st_mtime_ns)
        value = json.loads(LAYOUT.read_text())
        json.dumps(value, allow_nan=False)      # a browser cannot read NaN
        wrong = None if isinstance(value, dict) and ("docked" in value or "windows" in value) else "it has no docked and no windows"
    except FileNotFoundError:
        return {**first_layout(), "closed": []}, "", None
    except (OSError, ValueError, RecursionError) as e:
        wrong = f"it cannot be read: {e}"
    return (None, version, wrong) if wrong else (value, version, None)


def save_layout(value, version):
    """Save it, unless the file changed since the page read it. The agent may have just written it."""
    with layout_lock:
        if not isinstance(value, dict) or layout()[1] != version:
            return None
        write_json(LAYOUT, value)
        return layout()[1]


def reset():
    """Back to the first layout and look. The agent's files are moved aside, not deleted."""
    with layout_lock:
        put_aside.clear()
        for file in (LAYOUT, STYLE):
            if file.exists():
                old = file.with_name(f"{file.stem}.old{file.suffix}")
                file.replace(old)
                put_aside[file] = old
        news[:] = [f"The user pressed Reset on the page. These files were moved aside: {', '.join(map(str, put_aside.values()))}"]
        write_json(LAYOUT, first_layout())
        return layout()[1]


def undo_reset():
    with layout_lock:
        if not put_aside:
            return None
        for file, old in put_aside.items():
            if old.exists() and (file == LAYOUT or not file.exists()):
                old.replace(file)
        put_aside.clear()
        news.clear()
        return layout()[1]


def write_json(file, value):
    new = file.with_name(f".{file.name}.{time.time_ns()}")      # so that nobody reads half a file
    new.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    new.replace(file)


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
    if wrong := layout()[2]:
        said.append(f"Problem in {LAYOUT}: {wrong}")
    while news:
        said.append(news.pop())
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

def shell(cid, command, wait=None):
    """Run a command. Gives what the model is told, and whether it went to the background without the model asking."""
    try:
        wait = WAIT if wait is None else float(wait)
    except (TypeError, ValueError):
        wait = WAIT
    job, turn = OUTPUT / str(time.time_ns()), turns[cid]
    script, out, codes = (job.with_suffix(s) for s in (".sh", ".txt", ".codes"))
    # The command goes in a file, so that `pkill -f` and `pgrep -f` do not match the shell that runs them.
    script.write_text(f"PATH={TOOLS}:$PATH\ntrap 'echo \"${{PIPESTATUS[*]}}\" > {codes}' EXIT\n{command}\n")
    with out.open("wb") as f:
        proc = subprocess.Popen(["/bin/bash", "-l", script], cwd=HOME, stdin=subprocess.DEVNULL, stdout=f,
                                stderr=subprocess.STDOUT, start_new_session=True,
                                env={**os.environ, "NOVUM_JOB": job.name})
    turn["proc"], began = proc, time.monotonic()
    # When the user sends a message, stop waiting, but let quick commands finish.
    while proc.poll() is None and (past := time.monotonic() - began) < wait and not (turn["hurry"] and past > 1):
        time.sleep(0.02)
    turn["proc"] = None
    background = proc.returncode is None
    if background:
        why = "It is in the background because the user sent a message. Answer that now, before anything else. " if turn["hurry"] and wait > 0 else ""
        status = f"still running, pid {proc.pid}, output in {out}. {why}You get a message when it ends, so do not wait for it or check on it."
        job.with_suffix(".job").write_text(json.dumps({"chat": cid, "pid": proc.pid, "command": command}))
        threading.Thread(target=report, args=(cid, proc, job, command), daemon=True).start()
    else:
        status = ended(proc, job)
    text = out.read_text(errors="replace")
    if len(text) > SHOW:
        text = f"{text[:SHOW // 2]}\n[... middle cut, full output in {out} ...]\n{text[-SHOW // 2:]}"
    return {"role": "tool", "tool_name": "shell", "content": f"{text}\n[{status}]".strip()}, background and wait > 0


def ended(proc, job):
    codes, status = job.with_suffix(".codes"), f"exit code {proc.returncode}"
    parts = tail(codes).split()     # a failure earlier in a pipe is easy to miss
    if parts and parts[-1] == str(proc.returncode) and any(p not in ("0", "141") for p in parts[:-1]):
        status += f", but parts of the pipe ended with {' | '.join(parts)}"
    for suffix in (".codes", ".sh", ".job"):
        job.with_suffix(suffix).unlink(missing_ok=True)
    return status


def report(cid, proc, job, command):
    """Tell the agent when a command in the background ends."""
    proc.wait()
    out = job.with_suffix(".txt")
    notify(cid, f"The command with pid {proc.pid} ended: {ended(proc, job)}. It was: {command[:200]}\n"
                f"Its output is in {out}. The end of it:\n{tail(out, 2000)}")


def notify(cid, text):
    """A message from the core. It wakes the agent, unless the user stopped the chat."""
    message = {"role": "system", "content": text}
    with lock:
        history = read(chat_file(cid))
        if not history:     # the chat was deleted
            return
        if cid not in turns and history[-1].get("content") == STOPPED:
            append(chat_file(cid), message)
            append(chat_file(cid), {"role": "assistant", "content": STOPPED})
            return
    start(cid, message)


def step(cid, turn):
    message, cut = ask(cid), False
    append(chat_file(cid), message)
    for call in message.get("tool_calls") or []:
        args = call["function"].get("arguments") or {}
        if turn["stop"]:
            text = "[the user pressed stop, this was not run]"
        elif cut:       # it may need the one before it to be done
            text = "[not run, because the command before it is still running]"
        elif call["function"]["name"] != "shell" or not isinstance(args.get("command"), str):
            text = "[not run: the only tool is shell, with a command]"
        else:
            result, cut = shell(cid, args["command"], args.get("wait"))
            append(chat_file(cid), result)
            continue
        append(chat_file(cid), {"role": "tool", "tool_name": "shell", "content": text})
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
                turn["hurry"] = False
                history = read(chat)
                unanswered = history and history[-1]["role"] != "assistant"
                if turn["stop"] or not unanswered:
                    if unanswered:      # mark the end, so a restart does not carry on with it
                        append(chat, {"role": "assistant", "content": STOPPED})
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
            turns[cid]["hurry"] |= bool(message) and message["role"] == "user"
            return
        turns[cid] = {"stop": False, "hurry": False, "proc": None}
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
        if last.get("tool_calls") or last.get("role") in ("user", "system") or waiting_file(cid).exists():
            start(cid)
    for file in OUTPUT.glob("*.job"):
        for job in read(file, "chat"):
            notify(job["chat"], f"The computer restarted, which ended the command with pid {job['pid']}. It was: {job['command'][:200]}\n"
                                f"Its output until then is in {file.with_suffix('.txt')}.")
        file.unlink()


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
    """The page, and the core's own views."""
    folder = OWN_VIEWS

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
        elif path in ("/novum.js", "/novum.css"):
            self.send_file(CORE, path[1:])
        elif path == "/api/views":
            place, version, wrong = layout()
            style = str(STYLE.stat().st_mtime_ns) if STYLE.is_file() else None
            self.send({"views": views(), "layout": place, "version": version, "problem": wrong, "style": style})
        elif path == "/style.css":
            self.send_file(HOME, "style.css")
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
        elif parts[0] != "api":
            self.send_view(path)
        else:
            self.send({"error": "not found"}, code=404)

    def send_view(self, path):
        view = re.fullmatch(r"/([^./][^/]*)/(.*)", path, re.S)
        if view:
            self.send_file(self.folder / view[1], view[2] or "index.html")
        else:
            self.send({"error": "not found"}, code=404)

    def do_POST(self):
        chat = re.fullmatch(r"/api/chats/([\w-]+)(/stop)?", self.path)
        place = re.fullmatch(r"/api/layout(/reset|/undo)?", self.path)
        # Requiring JSON stops other websites from posting here through the user's browser.
        if not (chat or place) or self.headers.get("Content-Type") != "application/json":
            return self.send({"error": "bad request"}, code=400)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if place:
            version = {"/reset": reset, "/undo": undo_reset}[place[1]]() if place[1] else save_layout(body.get("layout"), body.get("version"))
            return self.send({"version": version}, code=200 if version else 409)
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
    """The agent's views, on a port of their own. To a browser that is another website, so they cannot touch the page
    or the core's own views. They can use the same /api."""
    folder = VIEWS

    def do_GET(self):
        if self.path.partition("?")[0] == "/":
            return self.send({"error": "not found"}, code=404)
        super().do_GET()

    def do_POST(self):
        """Save a data file: /<view>/<name>.json. Or run a program: /<view>/<program>, with a list of arguments."""
        if self.path.startswith("/api/"):
            return super().do_POST()
        m = re.fullmatch(r"/([^./][^/]*)/(.+)", unquote(self.path), re.S)
        if not m or not (VIEWS / m[1]).is_dir() or self.headers.get("Content-Type") != "application/json":
            return self.send({"error": "bad request"}, code=400)
        try:
            value = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        except ValueError:
            return self.send({"error": "this is not JSON"}, code=400)
        if m[2].endswith(".json"):
            if not re.fullmatch(r"[\w-][\w.-]*", m[2]):
                return self.send({"error": "bad request"}, code=400)
            write_json(VIEWS / m[1] / m[2], value)
            return self.send({"ok": True})
        file = program(m[1], m[2])
        if not file:
            return self.send({"error": f"there is no program {m[2]} in the view's folder or in {TOOLS}, or it is not executable"}, code=404)
        if not isinstance(value, list) or not all(isinstance(a, str) and "\0" not in a for a in value):
            return self.send({"error": "the arguments must be a list of texts"}, code=400)
        self.run(file, value, VIEWS / m[1])

    def run(self, file, args, folder):
        """Answer with a line of JSON for each line the program prints, {"out": text} or {"err": text}, and at the end {"code": number}."""
        writing = threading.Lock()

        def tell(message):
            try:
                with writing:
                    self.wfile.write(json.dumps(message).encode() + b"\n")
            except OSError:     # the view is gone, which is noticed below
                pass

        def pass_on(pipe, kind):
            for line in pipe:
                tell({kind: line.decode(errors="replace")})

        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            proc = subprocess.Popen([file, *args], cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    start_new_session=True, env={**os.environ, "PYTHONUNBUFFERED": "1"})
        except OSError as e:
            tell({"err": f"{e}\n"})
            return tell({"code": 126})
        readers = [threading.Thread(target=pass_on, args=a, daemon=True) for a in ((proc.stdout, "out"), (proc.stderr, "err"))]
        for r in readers:
            r.start()
        while proc.poll() is None:
            # The view was closed or loaded again, or it called stop.
            if select.select([self.connection], [], [], 0.05)[0] and not self.connection.recv(1, socket.MSG_PEEK):
                kill(proc)
                proc.wait()
        for r in readers:
            r.join(1)       # not for ever, because something it left running can hold on to the output
        tell({"code": proc.returncode})


if __name__ == "__main__":
    make_folders()
    if not LAYOUT.exists():
        write_json(LAYOUT, layout()[0])
    os.environ["PATH"] = f"{TOOLS}:{os.environ['PATH']}"
    for row in read(LOG, "chat"):
        used[row["chat"]] = row.get("tokens_in", 0) + row.get("tokens_out", 0)
    server = ThreadingHTTPServer(("0.0.0.0", 4100), Web)
    threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 4109), Views).serve_forever, daemon=True).start()
    threading.Thread(target=services, daemon=True).start()
    resume()
    print("chat is on port 4100", flush=True)
    server.serve_forever()
