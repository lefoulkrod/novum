"""What the tests put in the place of services: programs that run in containers, and write down what they are sent."""
# A user message that is a JSON list of commands is a script: the fake model runs them in order, then says "done".
# A command can be [command, wait, why], and {"together": [...]} is several in one step. It thinks before it answers BREAK, and breaks on the way the first time.
FAKE = r'''
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
broken = []
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b'{"models": [{"name": "fake"}, {"name": "blind"}]}')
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
            parts = [{"message": {**m, "content": m["content"][:2]}}, {"message": {"role": "assistant", "content": m["content"][2:]}}, {"message": {"role": "assistant", "content": ""}, "done": True, "prompt_eval_count": 100, "eval_count": 10}]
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
def wrong(body, headers):
    seen, waits = set(), []
    if headers["X-Api-Key"] != "key" or headers["anthropic-version"] != "2026-10-21": return "headers"
    if body["thinking"].get("block_binding") and "thinking-binding-controls-2026-08-01" not in headers["anthropic-beta"]: return "block_binding: Extra inputs are not permitted"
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
        def model(name, adaptive=True): return {"id": name, "lifecycle": "active", "max_input_tokens": 200000, "capabilities": {"image_input": {"supported": True}, "thinking": {"types": {"adaptive": {"supported": adaptive}}}}}
        if self.headers["X-Api-Key"] != "key": self.answer(401, '{"error": {"message": "invalid x-api-key"}}')
        elif self.path.startswith("/v1/models?"): self.answer(200, json.dumps({"data": [model("claude-new"), model("claude-small"), model("claude-old", False)]}))
        else: self.answer(200, json.dumps(model(self.path.split("/")[-1])))
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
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
        thought, blocks, end = f"thought {len(body['messages'])}", [], "end_turn"
        if ran < len(todo): end = "tool_use"; blocks = [("tool_use", {"id": f"toolu_{len(body['messages'])}", "name": "shell", "input": {}}, "input_json_delta", "partial_json", json.dumps({"command": todo[ran]}))]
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
