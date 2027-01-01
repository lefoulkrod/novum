"""What the tests put in the place of services: programs that run in containers, and write down what they are sent."""
# A user message that is a JSON list of commands is a script: the fake model runs them in order, then says "done".
# A command can be [command, wait, why], {"look": path} looks at a picture, and {"together": [...]} is several in one step. What comes after SAY is its answer. It thinks before it answers BREAK, and breaks on the way the first time.
FAKE = r'''
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
broken, loaded = [], {}
def call(c): return {"function": {"name": "look", "arguments": {"path": c["look"]}} if isinstance(c, dict) else {"name": "shell", "arguments": dict(zip(("command", "wait", "why"), c if isinstance(c, list) else [c]))}}
def repair(messages):
    """What the agent that repairs does: /tmp/repair.json has {part of the first message: [[commands, answer] for each message to it]}. Without that, there is no answer."""
    said = [m["content"] for m in messages if m["role"] == "user"]
    turns = next(t for part, t in json.load(open("/tmp/repair.json")).items() if part in said[0])
    return turns[min(len(said), len(turns)) - 1]
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers()
        if self.path == "/api/ps": self.wfile.write(json.dumps({"models": [{"name": n, "context_length": l} for n, l in loaded.items()]}).encode()); return
        self.wfile.write(b'{"models": [{"name": "fake"}, {"name": "blind"}, {"name": "embed"}, {"name": "talk", "capabilities": ["completion"]}]}')
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            out = {"model_info": {"fake.context_length": 4000}, "capabilities": {"blind": ["completion", "tools"], "embed": ["embedding"]}.get(body["model"], ["completion", "tools", "vision"])}
            if body["model"] in ("fake", "levels"): out["thinking"] = {"values": [True, False, *(["low", "high"] if body["model"] == "levels" else [])], "default": True}
        else:
            open("/tmp/requests.jsonl", "a").write(json.dumps(body["messages"]) + "\n")
            open("/tmp/tools.jsonl", "a").write(json.dumps([body["model"], [t["function"]["name"] for t in body["tools"]]]) + "\n")
            if "think" in body: open("/tmp/thinks.jsonl", "a").write(json.dumps(body["think"]) + "\n")
            loaded[body["model"]] = 120 if body["model"] == "levels" else 1000       # less than it could take
            if "TOO-ODD" in json.dumps(body["messages"]):
                self.send_response(400); self.end_headers(); self.wfile.write(b'{"error": "odd prompt"}'); return
            if "TOO-BIG" in json.dumps(body["messages"]) and body.get("truncate") is body.get("shift") is False:
                self.send_response(400); self.end_headers(); self.wfile.write(b'{"error": "the prompt is longer than the context length currently available to the model"}'); return
            todo, ran = [], 0
            for m in body["messages"]:
                if m["role"] == "user" and m["content"].startswith("["): todo, ran = json.JSONDecoder().raw_decode(m["content"])[0], 0
                elif m["role"] == "tool": ran += 1
                elif m["role"] == "user": ran = 0 if "You are novum itself" in body["messages"][0]["content"] else ran
            m = {"role": "assistant", "content": "done"}
            if body["messages"][-1]["content"].startswith("SAY "): m["content"] = body["messages"][-1]["content"][4:]
            if "You are novum itself" in body["messages"][0]["content"]:
                try: todo, m["content"] = repair(body["messages"])
                except (OSError, StopIteration): self.send_response(401); self.end_headers(); self.wfile.write(b"no"); return      # it is not asked again at once
            if ran < len(todo): m = {"role": "assistant", "content": "", "tool_calls": [call(c) for c in (todo[ran]["together"] if isinstance(todo[ran], dict) and "together" in todo[ran] else [todo[ran]])]}
            parts = [{"message": {**m, "content": m["content"][:2]}}, {"message": {"role": "assistant", "content": m["content"][2:]}}, {"message": {"role": "assistant", "content": ""}, "done": True, "prompt_eval_count": 100, "prompt_eval_cached_count": 80, "eval_count": 10}]
            if body["messages"][-1]["content"] == "BREAK":
                parts.insert(0, {"message": {"role": "assistant", "content": "", "thinking": "hm"}})
                if not broken: broken.append(1); parts[2:] = [{"error": "it broke"}]
            self.send_response(200); self.end_headers()
            for p in parts: self.wfile.write(json.dumps(p).encode() + b"\n"); self.wfile.flush()
            return
        data = json.dumps(out).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def log_message(self, *a): pass
ThreadingHTTPServer(("127.0.0.1", 9999), H).serve_forever()
'''
# The API of Claude, as strict as the real one about what is sent. It signs its thinking, and sends an answer in parts. A script works as above.
# What the user says can also ask for an answer that is cut off, refused or broken on the way.
CLAUDE = r"""
import hashlib, json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
broken = []
def known(headers): return (headers["X-Api-Key"] or "").startswith("novum-claude-")       # the fake token of the secret with that name
def wrong(body, headers):
    seen, waits = set(), []
    if headers["anthropic-version"] != "2026-10-21": return "headers"
    if body["thinking"].get("block_binding") and "thinking-binding-controls-2026-08-01" not in headers["anthropic-beta"]: return "block_binding: Extra inputs are not permitted"
    if body.get("output_config", {"effort": "low"}) not in ({"effort": "low"}, {"effort": "high"}): return "output_config: this model does not support it"
    if len([b for m in body["messages"] for b in m["content"] if "cache_control" in b]) + 1 > 4: return "too much cache_control"
    for n, m in enumerate(body["messages"]):
        kinds = [b["type"] for b in m["content"]]
        if m["role"] != ("user", "assistant")[n % 2] or not kinds: return f"messages.{n}: wrong role or empty"
        if any(b["type"] == "text" and not b["text"].strip() for b in m["content"]): return f"messages.{n}: text content blocks must be non-empty"
        results = [b["tool_use_id"] for b in m["content"] if b["type"] == "tool_result"]
        if sorted(results) != sorted(waits) or kinds[:len(results)] != ["tool_result"] * len(results): return f"messages.{n}: tool_use without tool_result, or not first"
        waits = [b["id"] for b in m["content"] if b["type"] == "tool_use"]
        if seen & set(waits): return "tool_use ids must be unique"
        seen |= set(waits)
        for b in m["content"]:
            if b["type"] == "thinking" and b["signature"] != hashlib.sha256(b["thinking"].encode()).hexdigest(): return "Invalid signature in thinking block"
    return "the last message must be of the user" if m["role"] != "user" or waits else None
class H(BaseHTTPRequestHandler):
    def answer(self, status, out, kind="application/json"):
        self.send_response(status); self.send_header("Content-Type", kind); self.end_headers(); self.wfile.write(out.encode())
    def do_GET(self):
        def model(name, adaptive=True): return {"id": name, "lifecycle": "active", "max_input_tokens": 200000, "capabilities": {"image_input": {"supported": True}, "effort": {"supported": True, "low": {"supported": True}, "high": {"supported": True}, "max": {"supported": False}}, "thinking": {"types": {"adaptive": {"supported": adaptive}}}}}
        if not known(self.headers): self.answer(401, '{"error": {"message": "invalid x-api-key"}}')
        elif self.path.startswith("/v1/models?"): self.answer(200, json.dumps({"data": [model("claude-new"), model("claude-small"), model("claude-old", False)]}))
        else: self.answer(200, json.dumps(model(self.path.split("/")[-1])))
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not known(self.headers): return self.answer(401, '{"error": {"message": "invalid x-api-key"}}')
        why = wrong(body, self.headers)
        open("/tmp/claude.jsonl", "a").write(json.dumps({"body": body, "wrong": why}) + "\n")
        if why: return self.answer(400, json.dumps({"error": {"message": why}}))
        todo, ran, said = [], 0, ""
        for m in body["messages"]:
            for b in m["content"]:
                if m["role"] == "user" and b["type"] == "text":
                    if b["text"].startswith("<system-message>"): continue
                    said = b["text"]
                    if said.startswith('["'): todo, ran = json.JSONDecoder().raw_decode(said)[0], 0
                elif b["type"] == "tool_result": ran += 1
        if "LONG" in said: return self.answer(400, '{"error": {"message": "prompt is too long: 200001 tokens > 200000 maximum"}}')
        thought, blocks, end = f"thought {len(body['messages'])}", [], "end_turn"
        if ran < len(todo): do = {"path": todo[ran]["look"]} if isinstance(todo[ran], dict) else {"command": todo[ran]}; end = "tool_use"; blocks = [("tool_use", {"id": f"toolu_{len(body['messages'])}", "name": "look" if "path" in do else "shell", "input": {}}, "input_json_delta", "partial_json", json.dumps(do))]
        else: blocks = [("text", {"text": ""}, "text_delta", "text", "claude is done")]
        if "CUT" in said: end = "max_tokens"; blocks.append(("tool_use", {"id": "toolu_cut", "name": "shell", "input": {}}, "input_json_delta", "partial_json", '{"command": "touch /tmp/cu'))
        if "REFUSE" in said: end, blocks = "refusal", []
        events = [{"type": "message_start", "message": {"usage": {"input_tokens": 5, "cache_read_input_tokens": 95, "output_tokens": 1}}}, {"type": "ping"},
                  {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": "", "signature": ""}},
                  {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": thought}},
                  {"type": "content_block_delta", "index": 0, "delta": {"type": "signature_delta", "signature": hashlib.sha256(thought.encode()).hexdigest()}}]
        for n, (kind, more, delta, field, text) in enumerate(blocks, 1):
            events += [{"type": "content_block_start", "index": n, "content_block": {"type": kind, **more}}, *({"type": "content_block_delta", "index": n, "delta": {"type": delta, field: p}} for p in (text[:9], text[9:]))]
        events += [{"type": "message_delta", "delta": {"stop_reason": end}, "usage": {"output_tokens": 10}}, {"type": "message_stop"}]
        if "BREAK" in said and not broken.count(body["system"][0]["text"]): broken.append(body["system"][0]["text"]); events[4:] = [{"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}]
        self.answer(200, "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events), "text/event-stream")
    def log_message(self, *a): pass
ThreadingHTTPServer(("127.0.0.1", 9998), H).serve_forever()
"""
# A service on the internet, with a site that is not the agent's friend beside it. It writes down all it is sent.
# To sign in, the code is the challenge from the link, so that only the program that made the link can use it. What comes after /token says how the
# service is: it ends the sign-in (ends), cannot renew it until there is a file /service/up (down), or never renews one (once).
SERVICE = r'''
import base64, hashlib, json, os, ssl, subprocess, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs
subprocess.run("""cd /service && openssl req -x509 -newkey rsa:2048 -nodes -keyout key.pem -out cert.pem -days 2 -subj /CN=test \\
  -addext subjectAltName=DNS:api.test,DNS:other.test,IP:$(hostname -i) && cp cert.pem trusted.pem && cat /etc/ssl/certs/ca-certificates.crt >> trusted.pem
  openssl req -x509 -newkey rsa:2048 -nodes -keyout wrong-key.pem -out wrong.pem -days 2 -subj /CN=wrong -addext subjectAltName=DNS:wrong.test""", shell=True, check=True, capture_output=True)
refresh, given = ["first"], [0]
def sign_in(how, new):
    """The answer to who signs in, or renews that, at a service that is not at its best."""
    if new: return 200, {"access_token": f"real-access-{how}", **({"expires_in": 3600} if how == "once" else {"expires_in": 1, "refresh_token": f"real-refresh-{how}"})}
    if how == "ends": return 400, {"error": "invalid_grant"}
    return (200, {"access_token": "real-access-up", "expires_in": 3600}) if os.path.exists("/service/up") else (503, {"error": "busy"})
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def answer(self):
        body = self.rfile.read(int(self.headers["Content-Length"] or 0)).decode()
        with open("/service/requests.jsonl", "a") as f: f.write(json.dumps({"line": self.requestline, "headers": dict(self.headers), "body": body}) + "\n")
        out, status, more = b"hello", 200, {}
        if self.path.startswith("/token"):
            form = {k: v[0] for k, v in parse_qs(body).items()}
            made = base64.urlsafe_b64encode(hashlib.sha256(form.get("code_verifier", "").encode()).digest()).decode().rstrip("=")
            if form.get("client_secret") != "app-secret" or (form["code"] != made if form["grant_type"] == "authorization_code" else form["refresh_token"] not in (refresh[0], "real-refresh-ends", "real-refresh-down")):
                out, status = b'{"error": "invalid_grant"}', 400
            elif how := self.path[len("/token/"):]:
                status, said = sign_in(how, form["grant_type"] == "authorization_code"); out = json.dumps(said).encode()
            else:
                time.sleep(0.3); given[0] += 1; refresh[0] = f"real-refresh-{given[0]}"
                out = json.dumps({"access_token": f"real-access-{given[0]}", "refresh_token": refresh[0], "expires_in": 60 if given[0] == 1 else 3600}).encode()
        elif self.path == "/moved": out, status, more = b"", 302, {"Location": "https://other.test/stolen"}
        elif self.path == "/socket":
            self.send_response(101); self.send_header("Upgrade", "websocket"); self.send_header("Connection", "Upgrade"); self.end_headers(); self.wfile.flush()
            self.close_connection = True; self.wfile.write(b"heard " + self.connection.recv(100)); return
        elif self.path == "/slow":
            self.send_response(200); self.send_header("Content-Length", "10"); self.end_headers()
            self.wfile.write(b"first"); self.wfile.flush(); time.sleep(3); self.wfile.write(b"later"); return
        self.send_response(status); self.send_header("Content-Length", str(len(out)))
        for k, v in more.items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(out)
    do_GET = do_POST = do_TRACE = answer
    def log_message(self, *a): pass
def serve(port, name):
    s = ThreadingHTTPServer(("0.0.0.0", port), H); s.daemon_threads = True
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain(f"/service/{name}.pem", "/service/key.pem" if name == "cert" else "/service/wrong-key.pem")
    s.socket = c.wrap_socket(s.socket, server_side=True); return s
import threading
threading.Thread(target=serve(8443, "wrong").serve_forever, daemon=True).start()
serve(443, "cert").serve_forever()
'''
# The services that work like OpenAI, each at its own path and as strict as its documentation says it is. A script works as above. A model that is called
# plain takes no pictures and does not show its thinking. What the user says can also ask for an answer that is cut off, refused or broken on the way.
COPIES = r"""
import hashlib, json, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
broken = set()
def signed(text): return hashlib.sha256(text.encode()).hexdigest()
def paired(calls, results): return "a call without its result, or the other way round" if sorted(calls) != sorted(results) or len(set(calls)) != len(calls) else None
def wrong_items(name, body):
    calls, results = [], []
    if set(body) - {"model", "input", "stream", "store", "instructions", "tools", "include", "reasoning", "prompt_cache_key"} or body["store"] is not False: return "Unknown parameter"
    if any(t["type"] != "function" or t["strict"] is not False or not t["name"] or not t["parameters"] for t in body["tools"]): return "tools"
    for i in body["input"]:
        kind = i.get("type", "message")
        if kind == "function_call": json.loads(i["arguments"]); calls.append(i["call_id"])
        elif kind == "function_call_output":
            if i["call_id"] not in calls: return "No tool call found for function call output"
            results.append(i["call_id"])
        elif kind == "reasoning":
            if i["encrypted_content"] != signed(i["summary"][0]["text"]): return "The encrypted content could not be verified"
        elif i["role"] == "user" and (not i["content"] or any(p["type"] not in ("input_text", "input_image") or p["type"] == "input_text" and not p["text"] for p in i["content"])): return "content"
        elif i["role"] not in ("user", "assistant", *(["developer"] if name == "openai" else [])): return "role"
    return paired(calls, results)
def wrong_messages(name, body):
    waits, turn = [], max([n for n, m in enumerate(body["messages"]) if m["role"] == "user"], default=0)
    if set(body) - {"model", "messages", "stream", "tools", "stream_options", *({"openrouter": ["reasoning", "session_id"], "mistral": ["prompt_cache_key"]}.get(name, []))} or name == "mistral" and "stream_options" in body: return "Extra inputs are not permitted"
    for n, m in enumerate(body["messages"]):
        if m["role"] == "system" and n: return "system message must be the first"
        if m["role"] == "tool":
            if m["tool_call_id"] not in waits: return "tool_call_id is not known"
            waits.remove(m["tool_call_id"]); continue
        if waits: return "a call without its result"
        if m["role"] != "assistant": continue
        if name == "deepseek" and body.get("tools") and not isinstance(m.get("reasoning_content"), str): return "The reasoning_content in the thinking mode must be passed back to the API."
        if name != "deepseek" and "reasoning_content" in m or name != "groq" and "reasoning" in m: return "property is unsupported"
        for d in m.get("reasoning_details") or []:
            if name != "openrouter" or d["signature"] != signed(d["text"]): return "reasoning_details"
        for k, c in enumerate(m.get("tool_calls") or []):
            json.loads(c["function"]["arguments"]); waits.append(c["id"])
            if set(c) - {"id", "type", "function", *(["extra_content"] if name == "google" else [])}: return "tool_calls: Extra inputs"
            if name == "mistral" and not re.fullmatch(r"[a-zA-Z0-9]{9}", c["id"]): return "Tool call id must be a-z, A-Z, 0-9, with a length of 9."
            if name == "google" and n > turn and not k and c.get("extra_content", {}).get("google", {}).get("thought_signature") not in ("skip_thought_signature_validator", signed(c["function"]["arguments"])): return "Function call is missing a thought_signature"
    return "a call without its result" if waits else None
def text_of(content): return content if isinstance(content, str) else "".join(p.get("text", "") for p in content or [])
class H(BaseHTTPRequestHandler):
    def answer(self, status, out, kind="application/json"):
        self.send_response(status); self.send_header("Content-Type", kind); self.end_headers(); self.wfile.write(out.encode())
    def fail(self, status, text, code=None):
        name = self.path.split("/")[1]
        out = {"error": {"message": text, "type": "invalid_request_error", "param": None, "code": code}}
        self.answer(status, json.dumps([out] if name == "google" else {"object": "error", "message": text, "type": code} if name == "mistral" else out))
    def allowed(self):
        if self.headers["Authorization"] not in (None, "Bearer bad") or self.path.startswith("/other/"): return True
        self.fail(400 if self.path.startswith("/google/") else 401, "API key not valid. Please pass a valid API key." if self.path.startswith("/google/") else "Incorrect API key provided")
    def do_GET(self):
        if not self.allowed(): return
        name, path = self.path.split("/", 2)[1:]
        more = {"openai": [{"id": "gpt-9-2026-01-01", "created": 5}, {"id": "gpt-9", "created": 5}, {"id": "gpt-8", "created": 3}, {"id": "gpt-image-9", "created": 9}, {"id": "text-embedding-9", "created": 9}],
                "google": [{"id": "models/gemini-8-flash"}, {"id": "models/gemini-9-flash"}, {"id": "models/gemini-9-flash-image"}, {"id": "models/gemma-9"}],
                "mistral": [{"id": i, "created": 5, "aliases": ["m-latest"] if i != "m-latest" else ["m-2612"], "max_context_length": 1000, "capabilities": {"completion_chat": True, "function_calling": True, "vision": True}} for i in ("m-2612", "m-latest")]
                         + [{"id": "m-ocr", "created": 5, "aliases": [], "capabilities": {"completion_chat": False, "function_calling": False}}],
                "groq": [{"id": "llama-9-instruct", "created": 5, "active": True, "context_window": 1000}, {"id": "whisper-9", "created": 6, "active": True}, {"id": "gone", "created": 7, "active": False}],
                "deepseek": [{"id": "deepseek-flash", "context_window": 1000, "input_modalities": ["text", "image"], "output_modalities": ["text"]}],
                "openrouter": [{"id": i, "created": c, "context_length": 1000, "architecture": {"input_modalities": ["text", "image"], "output_modalities": o}, **r} for i, c, o, r in (("b/two", 2, ["text"], {"reasoning": {"supported_efforts": None, "mandatory": True}}), ("a/one", 1, ["text"], {"reasoning": {"supported_efforts": ["high", "low"]}}), ("c/draws", 3, ["image", "text"], {}), ("d/image", 3, ["image"], {}))],
                "xai": [{"id": "grok-8", "created": 1, "input_modalities": ["text"], "output_modalities": ["text"], "aliases": []}, {"id": "grok-9", "created": 2, "input_modalities": ["text", "image"], "output_modalities": ["text"], "aliases": ["grok-latest"]}, {"id": "grok-imagine", "created": 3, "output_modalities": ["image"]}],
                "other": [{"id": "local"}, {"id": "text-embedding-local"}]}[name]
        if path in ("v1/models", "v1/models?supported_parameters=tools", "v1/language-models"): self.answer(200, json.dumps({"models" if name == "xai" else "data": more}))
        elif name == "xai": self.answer(200, json.dumps({"id": path.split("/")[-1], "context_length": 1000}))
        else: self.fail(404, "not found")
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self.allowed(): return
        name, path = self.path.split("/", 2)[1:]
        new = name in ("openai", "xai")
        said = body["input"] if new else body["messages"]
        why = "Unknown path" if path != ("v1/responses" if new else "v1/chat/completions") else wrong_items(name, body) if new else wrong_messages(name, body)
        plain, pictures = body["model"] == "plain", "data:image/png;base64," in json.dumps(said)
        if self.headers["Authorization"] == "Bearer poor" or body["model"] == "gpt-8": return self.fail(429, "You exceeded your current quota", "insufficient_quota")
        if plain and "reasoning" in body: return self.fail(400, "Your organization must be verified to generate reasoning summaries.")
        if plain and "include" in body: return self.fail(400, "Encrypted content is not supported with this model.")
        if plain and pictures: return self.fail(400, "This model does not support image input")
        with open("/tmp/copies.jsonl", "a") as f: f.write(json.dumps({"service": name, "body": body, "wrong": why}) + "\n")
        if why: return self.fail(400, why)
        todo, ran, asked = [], 0, ""
        for m in said:
            if m.get("role") == "user" and not (t := text_of(m["content"])).startswith("<system-message>"):
                asked = t
                if t.startswith('["'): todo, ran = json.JSONDecoder().raw_decode(t)[0], 0
            elif m.get("role") == "tool" or m.get("type") == "function_call_output": ran += 1
        if "LONG" in asked: return self.fail(400, {"google": "The input token count (1048577) exceeds the maximum number of tokens allowed (1048576).", "xai": "This model's maximum prompt length is 1000 but the request contains 1001 tokens.",
                                                   "mistral": "Prompt contains 1001 tokens, too large for model with 1000 maximum context length"}.get(name, "Your input exceeds the context window of this model."))
        call = json.dumps({"command": todo[ran]}) if ran < len(todo) else None
        thought, words = f"thought {len(said)}", ["" if call else f"{name} ", "" if call else "is done"]
        end = "length" if "CUT" in asked else "content_filter" if "REFUSE" in asked else "tool_calls" if call else "stop"
        parts = (self.items if new else self.chunks)(name, thought, words, call or ('{"command": "touch /tmp/cu' if end == "length" else None), end, len(said), plain)
        if "BREAK" in asked and name not in broken: broken.add(name); parts = parts[:1]
        self.answer(200, ": keep-alive\n\n" + "".join(f"data: {json.dumps(p)}\n\n" for p in parts) + "data: [DONE]\n\n", "text/event-stream")
    def items(self, name, thought, words, call, end, n, plain):
        out, items = [], []
        def done(item): out.append({"type": "response.output_item.done", "output_index": len(items), "item": item}); items.append(item)
        if not plain:
            out += [{"type": "response.reasoning_summary_text.delta", "output_index": 0, "summary_index": 0, "delta": d} for d in (thought[:4], thought[4:])]
            done({"id": f"rs_{n}", "type": "reasoning", "summary": [{"type": "summary_text", "text": thought}], "encrypted_content": signed(thought)})
        if words[0] and end != "content_filter":
            out += [{"type": "response.output_text.delta", "output_index": len(items), "content_index": 0, "delta": w} for w in words]
            done({"id": f"msg_{n}", "type": "message", "role": "assistant", "status": "completed", "phase": "final_answer", "content": [{"type": "output_text", "text": "".join(words), "annotations": []}]})
        if call:
            at = {"output_index": len(items)}
            out += [{"type": "response.output_item.added", **at, "item": {"id": f"fc_{n}", "type": "function_call", "call_id": f"call_{n}", "name": "shell", "arguments": "", "status": "in_progress"}},
                    *({"type": "response.function_call_arguments.delta", **at, "item_id": f"fc_{n}", "delta": a} for a in (call[:9], call[9:]))]
            done({"id": f"fc_{n}", "type": "function_call", "call_id": f"call_{n}", "name": "shell", "arguments": call, "status": "completed"})
        usage = {"input_tokens": 100, "input_tokens_details": {"cached_tokens": 80}, "output_tokens": 10}
        if end in ("length", "content_filter"): return [*out, {"type": "response.incomplete", "response": {"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens" if end == "length" else end}, "output": items, "usage": usage}}]
        return [*out, {"type": "response.completed", "response": {"status": "completed", "output": items, "usage": usage}}]
    def chunks(self, name, thought, words, call, end, n, plain):
        halves = [] if plain else [thought[:4], thought[4:]]
        think = {"deepseek": lambda t: {"reasoning_content": t}, "groq": lambda t: {"reasoning": t}, "other": lambda t: {"reasoning_content": t},
                 "openrouter": lambda t: {"reasoning": t, "reasoning_details": [{"type": "reasoning.text", "text": t, "index": 0, "format": "x", "signature": signed(thought) if t == halves[1] else None}]},
                 "mistral": lambda t: {"content": [{"type": "thinking", "thinking": [{"type": "text", "text": t}]}]}}.get(name)
        deltas = [think(t) for t in halves] if think else []
        if end != "content_filter": deltas += [{"content": w} for w in words]
        if call and name == "google": deltas.append({"tool_calls": [{"id": f"call-{n}", "type": "function", "function": {"name": "shell", "arguments": call}, "extra_content": {"google": {"thought_signature": signed(call)}}}]})
        elif call: deltas += [{"tool_calls": [{"index": 0, "id": f"{n:09}", "type": "function", "function": {"name": "shell", "arguments": ""}}]}, *({"tool_calls": [{"index": 0, "function": {"arguments": a}}]} for a in (call[:9], call[9:]))]
        out = [{"choices": [{"index": 0, "delta": {"role": "assistant", **d}, "finish_reason": None}]} for d in deltas]
        return [*out, {"choices": [{"index": 0, "delta": {}, "finish_reason": end}]}, {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 10, **({"prompt_cache_hit_tokens": 80} if name == "deepseek" else {"prompt_tokens_details": {"cached_tokens": 80}})}}]
    def log_message(self, *a): pass
ThreadingHTTPServer(("127.0.0.1", 9997), H).serve_forever()
"""
