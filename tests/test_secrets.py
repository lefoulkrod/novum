"""Tests of Secrets from outside: what the service gets, what the agent can see, the commands in the terminal, and the window in a real browser.

A service on the internet runs in a container of its own, and writes down what it is sent. Every real secret here is called real-something, so that
test_no_leak can look for it at the end."""
import base64
import json
import os
import pty
import re
import subprocess
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse

from harness import IMAGE, NAME, PORT, VIEWS, check, compose, go, inside, until, web
from playwright.sync_api import Page, expect, sync_playwright

SIGN_IN, WINDOW = PORT + 10, PORT + 11
REAL = r"real-(key|access|refresh)|app-secret"
LIST = "/core/tools/secrets"
# What the first version with this name saved. A newer one has to read it.
SAVED = [{"name": "old", "hosts": ["api.test:443"], "header": "X-Api-Key", "fake": "novum-old-ABC", "key": "real-key-old"},
         {"name": "older", "hosts": ["api.test:443", "wrong.test:8443"], "fake": "novum-older-ABC", "key": "real-key-older"},
         {"name": "mailbox", "hosts": ["other.test:443"], "fake": "novum-mailbox-ABC", "key": "real-access-old", "sign_in": {
             "token_url": "https://api.test/token/down", "client_id": "app-id", "client_secret": "app-secret", "refresh": "real-refresh-down", "expires": "2099-01-02T03:04:05.6Z"}}]


def secrets(*args, answers=""):
    r = subprocess.run(["docker", "exec", "-i", f"{NAME}-secrets", "/secrets", *args], input=answers, capture_output=True, text=True, check=False)
    return r.stdout + r.stderr


def fake_token(text):
    return (re.findall(r"^\s*(novum-\S+)$", text, re.M) or ["none"])[-1]


def add(name, *hosts, secret):
    """Save a secret in the terminal. Gives its fake token."""
    return fake_token(secrets("add", name, *hosts, answers=f"{secret}\n"))


def listed(name):
    """What the agent knows of a secret."""
    return next((s for s in json.loads(inside(f"{LIST} --json")) if s["name"] == name), {})


def received(path):
    """What the service was sent."""
    text = subprocess.run(["docker", "exec", f"{NAME}-service", "cat", "/service/requests.jsonl"], capture_output=True, text=True, check=True).stdout
    return [r for r in map(json.loads, text.splitlines()) if f" {path} " in r["line"]]


def logins(path):
    """How each request for a path logged in at the service."""
    return [r["headers"].get("Authorization") or r["headers"].get("X-Api-Key") for r in received(path)]


def ask(method, path, body=None, **headers):
    """Call what the Secrets window calls."""
    req = urllib.request.Request(f"http://127.0.0.1:{WINDOW}{path}", json.dumps(body).encode() if body else None, {k.replace("_", "-"): v for k, v in headers.items()}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read().decode(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), e.headers


def file(script, text=""):
    """Run a script beside the file with the secrets, which no other container can read."""
    return subprocess.run(["docker", "run", "--rm", "-i", "--network", "none", "-v", f"{NAME}_keys:/data", "-w", "/data", IMAGE, "sh", "-c", script], input=text, capture_output=True, text=True, check=True).stdout


def test_fake_tokens():
    check("without keys, the list says so", "There are no secrets yet" in inside(LIST), inside(LIST))
    said = secrets("add", "one", "api.test", answers="real-key-1\n")
    fake = fake_token(said)
    check("a saved key gives a fake token", fake.startswith("novum-one-") and "real-key" not in said, said)
    other = fake_token(secrets("add", "--header", "X-Api-Key", "two", "api.test", answers="real-key-2\n"))
    found = json.loads(inside(f"{LIST} --json"))
    check("the agent gets a list of the fake tokens, with nothing else in it", found == [{"name": "one", "hosts": ["api.test"], "header": "Authorization", "fake": fake}, {"name": "two", "hosts": ["api.test"], "header": "X-Api-Key", "fake": other}], found)
    said = inside(f"{LIST}; {LIST} one; {LIST} three")
    check("the tool shows them, and gives one by its name", f"one: {fake}\n    for api.test" in said and f"\n{fake}\n" in said and "no secret called three. There is one, two." in said, said)
    check("only programs that know its name get the list", all("novum-one" not in inside(f"curl -s {how}") for how in ("-H 'Host: evil.test' http://secrets:8080/secrets", "-X POST http://secrets:8080/secrets", "http://secrets:4110/secrets")))
    out = inside(f"""
        curl -sS -H 'Authorization: Bearer {fake}' https://api.test/bearer
        curl -sS -H 'Authorization: token {fake}' https://api.test/word
        curl -sS -H 'Authorization: {fake}' https://api.test/alone
        curl -sS -u 'x-access-token:{fake}' https://api.test/basic
        curl -sS -u '{fake}:' https://api.test/user
        curl -sS -H 'X-Api-Key: {other}' https://api.test/header
        curl -sS -H 'Authorization: Bearer {fake}' -H 'X-Api-Key: {other}' https://api.test/both
        curl -sS -H 'X-Api-Key: {fake}' -H 'X-Note: {fake}' -A '{fake}' -d 'text={fake}' 'https://api.test/elsewhere?a={fake}&b=1;2'
        curl -sSk -H 'Authorization: Bearer {fake}' https://other.test/other
        curl -sSk -H 'Authorization: Bearer {fake}' https://api.test:8443/port
        curl -sSkL --location-trusted -H 'Authorization: Bearer {fake}' https://api.test/moved
        ANTHROPIC_BASE_URL=https://api.test /core/built-in/providers/anthropic --list
        curl -sS -H 'Authorization: Bearer mine' https://api.test/own
        curl -sS --http1.1 -H 'Authorization: Bearer {fake}' https://api.test/old
        sudo curl -sS -H 'Authorization: Bearer {fake}' https://api.test/sudo
        python3 -c "import urllib.request as u; print(u.urlopen(u.Request('https://api.test/python', headers={{'Authorization': 'Bearer {fake}'}})).read())"
    """)
    sent = {p: logins(p) for p in ("/bearer", "/word", "/alone", "/header", "/own", "/old", "/python", "/sudo")}
    check("the service gets the real key", sent == {"/bearer": ["Bearer real-key-1"], "/word": ["token real-key-1"], "/alone": ["real-key-1"], "/header": ["real-key-2"], "/own": ["Bearer mine"],
                                                    "/old": ["Bearer real-key-1"], "/python": ["Bearer real-key-1"], "/sudo": ["Bearer real-key-1"]}, (sent, out))
    check("also from the tool that asks Claude, which finds its key by itself", [r["headers"].get("X-Api-Key") for r in received("/v1/models?limit=1000")] == ["real-key-2"], (received("/v1/models?limit=1000"), out))
    basic = [base64.b64decode(value[6:]) for p in ("/basic", "/user") for value in logins(p)]
    check("also as the password or the name of a login", basic == [b"x-access-token:real-key-1", b"real-key-1:"], basic)
    both = [(r["headers"].get("Authorization"), r["headers"].get("X-Api-Key")) for r in received("/both")]
    check("also two in one request", both == [("Bearer real-key-1", "real-key-2")], both)
    rest = list(received(f"/elsewhere?a={fake}&b=1;2"))
    check("a fake token in any other place stays fake", len(rest) == 1 and "real-key" not in json.dumps(rest) and json.dumps(rest).count(fake) == 5, rest)
    check("traffic to another site is not opened", "certificate" in inside("curl -sS https://other.test/unopened 2>&1"))      # it shows its own, which nobody trusts
    away = received("/other") + received("/port") + received("/stolen")
    check("another site or port never gets a real key", len(away) == 3 and "real-key" not in json.dumps(away), away)

    out = inside(f"""
        curl -sS -w '%{{http_code}}' -H 'Host: other.test' -H 'Authorization: Bearer {fake}' https://api.test/host; echo
        curl -sS -w '%{{http_code}}' -X TRACE -H 'Authorization: Bearer {fake}' https://api.test/trace; echo
        curl -sS --noproxy '' -x http://secrets:8080 https://127.0.0.1:8080/ 2>&1; echo
        curl -sS -m 2 -H 'Authorization: Bearer {fake}' https://api.test/slow; echo
        curl -sS http://secrets:4110/callback 2>&1; echo
        ls -A /secrets; sudo touch /secrets/x 2>&1
    """)
    check("a request cannot name another site than the one it goes to", "421" in out and not received("/host"), out)
    check("a service cannot be asked to send the key back", "405" in out and not received("/trace"), out)
    check("the agent cannot reach the inside of the secrets container", "response 502" in out, out)
    check("an answer comes through as it is sent", "first" in out and "later" not in out, out)
    check("nothing listens for a sign-in when there is none", "Failed to connect" in out or "Could not connect" in out, out)
    check("the agent has only the certificate, and cannot change it", "certificate.pem\n" in out and "Read-only" in out, out)

    bad = add("bad", "wrong.test:8443", secret="real-key-3")
    out = inside(f"curl -sS -H 'Authorization: Bearer {bad}' https://wrong.test:8443/bad")
    check("a site with a wrong certificate gets nothing", "cannot reach wrong.test" in out and not received("/bad"), out)

    shown = secrets("list")
    check("the list shows no key", fake in shown and "real-key" not in shown, shown)
    check("a name is used once, and bad input is refused", "already" in secrets("add", "one", "api.test", answers="x\n") and "not a host" in secrets("add", "x", "https://api.test/", answers="x\n")
          and "empty" in secrets("add", "x", "api.test", answers="\n") and "small letters" in secrets("add", "X y", "api.test", answers="x\n") and "at least one host" in secrets("add", "x")
          and "no secret called x" in secrets("remove", "x"), shown)
    secrets("remove", "one")
    inside(f"curl -sS -H 'Authorization: Bearer {fake}' https://api.test/removed")
    check("a removed key is not used again", logins("/removed") == [f"Bearer {fake}"], received("/removed"))


def test_hosts():
    """The ways to write where a secret may go."""
    ip = subprocess.run(["docker", "exec", f"{NAME}-service", "hostname", "-i"], capture_output=True, text=True, check=True).stdout.strip()
    ways = {"ip": [ip], "large": ["API.Test"], "port": ["api.test:0443"], "twice": ["api.test", "api.test:443", "other.test"]}
    fakes = {name: add(name, *hosts, secret=f"real-key-{name}") for name, hosts in ways.items()}
    out = inside("".join(f"curl -sS -H 'Authorization: Bearer {fake}' https://{ip if name == 'ip' else 'api.test'}/hosts-{name}; " for name, fake in fakes.items()) +
                 f"curl -sS -H 'Authorization: Bearer {fakes['twice']}' https://other.test/hosts-twice; curl -sS -H 'Authorization: Bearer {fakes['large']}' https://API.TEST/hosts-large")
    sent = {name: logins(f"/hosts-{name}") for name in ways}
    check("a host can be an address, in large letters, with a port, or one of many", sent == {name: [f"Bearer real-key-{name}"] * (2 if name in ("large", "twice") else 1) for name in ways}, (sent, out))
    shown = {name: listed(name)["hosts"] for name in ways}
    check("and the list has each one once, in its usual form", shown == {"ip": [ip], "large": ["api.test"], "port": ["api.test"], "twice": ["api.test", "other.test"]}, shown)
    refused = {h: secrets("add", "refused", h, answers="x\n") for h in ("api.test:0", "api.test:65536", "api.test/path", "*.test", "user@api.test", "http:")}
    check("what is not a host is refused", all("is not a host" in said for said in refused.values()) and not listed("refused"), refused)
    for name, header in (("under", "api_key"), ("usual", "authorization")):
        secrets("add", "--header", header, name, "api.test", answers=f"real-key-{name}\n")
    check("a header has its own form too", (listed("under")["header"], listed("usual")["header"]) == ("api_key", "Authorization") and "not the name of a header" in secrets("add", "--header", "a b", "refused", "api.test", answers="x\n"), (listed("under"), listed("usual")))


def test_any_text():
    """A secret can be any text that can be sent."""
    odd = "real-key correct  horse: ñ🔑 \\\"'<&>%\ttail"
    ways = {"typed": lambda name: secrets("add", name, "api.test", answers=f"  {odd} \r\n\n"), "window": lambda name: ask("POST", "/secrets", {"name": name, "hosts": ["api.test"], "secret": f"\n {odd}\n"})[1],
            "pasted": lambda name: typed(name, f" {odd.replace(chr(9), ' ')} \n")}
    said = {name: save(name) for name, save in ways.items()}
    fakes = {name: listed(name).get("fake") for name in ways}
    inside("".join(f"curl -sS -H 'Authorization: Bearer {fake}' https://api.test/odd-{name}; curl -sS --http1.1 -u 'me:{fake}' https://api.test/odd-{name}; " for name, fake in fakes.items()))
    got = {name: [value.encode("latin-1").decode() for value in logins(f"/odd-{name}")] for name in ways}       # the service reads each byte as a letter
    check("a secret with spaces and any letters arrives as it is, in a header and in a login", {name: [v[0], base64.b64decode(v[1][6:]).decode()] if len(v) == 2 else v for name, v in got.items()}
          == {name: [f"Bearer {text}", f"me:{text}"] for name, text in (("typed", odd), ("window", odd), ("pasted", odd.replace("\t", " ")))}, (got, said))
    many = "real-key-first\nreal-key-second"
    refused = [secrets("add", "many-lines", "api.test", answers=f"{many}\n"), typed("many-lines", f"{many}\n"), typed("many-lines", f"{many.replace(chr(10), chr(13))}"), ask("POST", "/secrets", {"name": "many-lines", "hosts": ["api.test"], "secret": many})[1]]
    check("one with a line break in it is refused, however it is entered, and not cut", all("line break" in s and "real-" not in s for s in refused) and not listed("many-lines"), refused)
    r = subprocess.run(["docker", "exec", "-i", f"{NAME}-secrets", "/secrets", "add", "bytes", "api.test"], input=b"real-key-\xf1\n", capture_output=True, check=False)
    check("so is one that is not text", b"not text in UTF-8" in r.stderr and not listed("bytes") and "is empty" in secrets("add", "bytes", "api.test", answers=" \n "), r.stderr)


def typed(name, text):
    """Save a secret in a real terminal, as a person who pastes it there. Gives what the terminal shows."""
    ours, theirs = pty.openpty()
    p = subprocess.Popen(["docker", "exec", "-it", f"{NAME}-secrets", "/secrets", "add", name, "api.test"], stdin=theirs, stdout=theirs, stderr=theirs, close_fds=True)
    os.close(theirs)
    shown = b""
    try:
        while part := os.read(ours, 4096):
            shown += part
            if text and b"The secret for" in shown:
                os.write(ours, text.encode())
                text = ""
    except OSError:     # it ended
        pass
    os.close(ours)
    p.wait(timeout=10)
    return shown.decode(errors="replace")


def test_carried():
    """All that is not the secret goes to the service and back as it is."""
    fake = add("carried", "api.test", secret="real-key-carried")
    out = inside(f"""head -c 3000000 /dev/zero | tr '\\0' a > /tmp/big
        for v in 1.1 2; do curl -sS --http$v -w ' %{{http_code}} %{{http_version}}\\n' -H 'Authorization: Bearer {fake}' --data-binary @/tmp/big https://api.test/big; done; rm /tmp/big
        curl -sS --path-as-is -X POST -H 'Accept: a/b' -H 'X-Forwarded-For: me' -H 'Authorization: Bearer {fake}' 'https://api.test//a%2Fb/../c?x=%zz;y&x='
        curl -sS -D - -H 'Authorization: Bearer {fake}' https://api.test/moved""")
    big = [(len(r["body"]), r["headers"]["Authorization"]) for r in received("/big")]
    check("a large body arrives, with either version of HTTP", big == [(3_000_000, "Bearer real-key-carried")] * 2 and "hello 200 1.1\nhello 200 2\n" in out, (big, out))
    odd = received("//a%2Fb/../c?x=%zz;y&x=")
    check("the address, the method and the headers stay as they are", len(odd) == 1 and odd[0]["line"].startswith("POST ") and odd[0]["headers"]["Accept"] == "a/b" and not {"Via", "X-Forwarded-Host", "Accept-Encoding"} & {*odd[0]["headers"]}, odd)
    check("the answer has its status and headers", " 302" in out and "location: https://other.test/stolen" in out.lower(), out)
    said = inside(f"""python3 -c "
import http.client
c = http.client.HTTPSConnection('secrets', 8080, timeout=5); c.set_tunnel('api.test', 443)
c.request('GET', '/socket', headers={{'Connection': 'Upgrade', 'Upgrade': 'websocket', 'Authorization': 'Bearer {fake}'}})
r = c.getresponse(); print(r.status); c.sock.sendall(b'ping'); print(c.sock.recv(100))" """)
    check("a WebSocket works, with the secret", "101" in said and "heard ping" in said and logins("/socket") == ["Bearer real-key-carried"], (said, received("/socket")))


def test_secrets_page():
    """What the Secrets window calls. The agent can call it too, and say that it is a browser."""
    new = {"name": "page", "hosts": ["api.test"], "header": "X-Api-Key", "secret": "real-key-4"}
    parts = re.findall(r'(?:src|href)="(/[^"]+)"', ask("GET", "/")[1])
    check("the Secrets window has all its files", len(parts) == 3 and all(ask("GET", p)[0] == 200 for p in parts), parts)
    check("no page can have it in a frame", "frame-ancestors 'none'" in ask("GET", "/")[2]["Content-Security-Policy"])
    others = [{"Origin": f"http://127.0.0.1:{VIEWS}"}, {"Origin": f"http://127.0.0.1:{PORT}", "Sec_Fetch_Site": "same-site"}, {"Host": f"evil.test:{WINDOW}", "Origin": f"http://evil.test:{WINDOW}"}]
    check("views and other websites cannot use it", [ask("POST", "/secrets", new, **o)[0] for o in others] == [403] * 3 and not listed("page"))
    check("nor read it under a name of their own", ask("GET", "/secrets", Host=f"evil.test:{WINDOW}")[0] == 403 and "Access-Control-Allow-Origin" not in ask("GET", "/secrets", Origin="http://evil.test")[2])
    code, said, _ = ask("POST", "/secrets", new, Origin=f"http://127.0.0.1:{WINDOW}", Sec_Fetch_Site="same-origin")
    check("a key can be added", code == 200 and "real-key" not in said and json.loads(said) == listed("page"), said)
    agent = "curl -s -H 'Host: localhost:4111' http://secrets:4111/secrets"
    said = inside(f"""{agent} -d '{json.dumps({**new, "hosts": ["evil.test"], "secret": "mine"})}'; {agent}/page -X PUT -d '{{"hosts": ["evil.test"]}}'; {agent} -d '{{"secret": "real-key-5'; {agent}/page; {agent}""")
    check("the agent cannot read it there, or have it sent to another host", "already" in said and "real-key" not in said and "evil.test" not in said and listed("page")["hosts"] == ["api.test"], said)
    before = listed("page")
    code, said, _ = ask("PUT", "/secrets/page", {"hosts": ["other.test"], "header": "", "secret": "real-key-6"})
    check("it can be replaced, with all of it, and the fake token stays", code == 200 and "real-key" not in said and json.loads(said) == {**before, "hosts": ["other.test"], "header": "Authorization"} == listed("page"), said)
    inside(f"curl -sSk -H 'Authorization: Bearer {before['fake']}' https://other.test/replaced; curl -sSk -H 'X-Api-Key: {before['fake']}' https://api.test/replaced")
    check("the service gets the new one, and the old place nothing", logins("/replaced") == ["Bearer real-key-6", before["fake"]], received("/replaced"))
    now = listed("page")
    check("not without a secret or addresses, or if it is not there", [ask("PUT", f"/secrets/{n}", b)[0] for n, b in (("page", {"hosts": ["api.test"]}), ("page", {"secret": "x"}), ("nope", {"hosts": ["api.test"], "secret": "x"}))] == [400] * 3 and listed("page") == now)
    check("too much is refused", ask("POST", "/secrets", {**new, "name": "much", "secret": "x" * 70_000})[0] == 400 and not listed("much"))
    check("a key can be removed", ask("DELETE", "/secrets/page")[0] == 200 and ask("DELETE", "/secrets/page")[0] == 400 and not listed("page"))


def sign_in(name, token, *hosts, answer="code={code_challenge}&state={state}", meanwhile=lambda link, back: None):
    """Sign in to a service as the user does: open the link, and come back with an answer. Gives what the terminal says."""
    args = ["login", "--auth", "https://api.test/authorize?prompt=consent", "--token", f"https://api.test/token{token}", "--scope", "read write", name, *hosts]
    p = subprocess.Popen(["docker", "exec", "-i", f"{NAME}-secrets", "/secrets", *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert p.stdin and p.stdout
    p.stdin.write("app-id\napp-secret\n")
    p.stdin.flush()
    link = next((line.strip() for line in p.stdout if line.startswith("https://")), "")
    asked = {k: v[0] for k, v in parse_qs(urlparse(link).query).items()}
    back = urlparse(asked["redirect_uri"])
    meanwhile(link, back)
    web(f"{back.path}?{answer.format(**asked)}", port=back.port)
    return p.communicate(timeout=20)[0]


def test_sign_in():
    def meanwhile(link, back):
        q = {k: v[0] for k, v in parse_qs(urlparse(link).query).items()}
        check("signing in gives a link", q.get("prompt") == "consent" and q.get("scope") == "read write" and q.get("client_id") == "app-id" and "app-secret" not in link, link)
        check("an answer that is not ours is refused", back.port == SIGN_IN and web(f"{back.path}?code=x&state=wrong", port=back.port)[0] == 403)
        said = secrets("login", "--auth", "https://api.test/authorize", "--token", "https://api.test/token", "second", "api.test", answers="x\nx\n")
        check("there is one sign-in at a time", "another sign-in is waiting" in said, said)
    said = sign_in("mail", "", "other.test", meanwhile=meanwhile)
    fake = fake_token(said)
    check("signing in gives a fake token", fake.startswith("novum-mail-") and "real-" not in said, said)
    # The first key ends within a minute, so it is renewed. Many programs ask at once, and the old one works only once.
    out = inside(f"for i in 1 2 3 4 5 6; do curl -sS -H 'Authorization: Bearer {fake}' https://other.test/mail & done; wait")
    now = inside(f"{LIST}; {LIST} --json; curl -s http://secrets:8080/secrets; curl -s http://secrets:8080/secrets?all=1") + secrets("list") + ask("GET", "/secrets")[1]
    check("the list never has a real key, a refresh token or a secret", now.count(fake) == 6 and not re.search(r"real-|app-secret|app-id|refresh|token_url", now), now)
    check("a sign-in is renewed once, before it ends", logins("/mail") == ["Bearer real-access-2"] * 6 and len(received("/token")) == 2, (logins("/mail"), out))
    check("the list says that it is a sign-in", listed("mail").get("sign_in") is True and re.search(r"^mail  sign-in  other.test$", secrets("list"), re.M), listed("mail"))
    code, said, _ = ask("PUT", "/secrets/mail", {"hosts": ["api.test"], "secret": "x"})
    check("it cannot be replaced by a secret", code == 400 and "is a sign-in" in said and listed("mail")["hosts"] == ["other.test"], said)
    subprocess.run(["docker", "restart", "-t", "2", f"{NAME}-secrets"], check=True, capture_output=True)
    until(lambda: "hello" in inside(f"curl -sS -H 'Authorization: Bearer {fake}' https://other.test/again"))
    check("keys and certificate survive a restart of their container", logins("/again")[-1:] == ["Bearer real-access-2"], received("/again"))


def test_renewed():
    """Sign-ins at services that say no, are down, or do not renew them."""
    said = sign_in("no", "", "api.test", answer="error=access_denied&error_description=the+user+said+no&state={state}") + sign_in("no", "", "api.test", answer="code=wrong&state={state}")
    check("a sign-in that the service refuses is not saved", "access_denied" in said and "invalid_grant" in said and not listed("no"), said)
    said = secrets("login", "--auth", "http://api.test/authorize", "--token", "https://api.test/token", "no", "api.test", answers="x\nx\n")
    check("it needs addresses with https", "https://" in said and "Open this" not in said, said)
    fakes = {how: fake_token(sign_in(how, f"/{how}", "other.test")) for how in ("ends", "down", "once")}

    def use(how):
        return inside(f"curl -sS -w ' %{{http_code}}' -H 'Authorization: Bearer {fakes[how]}' https://other.test/{how}")
    out = until(lambda: "502" in (out := use("ends")) and out)      # the key works for a second
    check("the agent is told when a sign-in has ended", out and "has ended. Ask the user to sign in again" in out and "real-" not in out, out)
    out = until(lambda: "502" in (out := use("down")) and out)
    check("but not when the service is only down", out and "cannot be renewed now. Try again later" in out, out)
    subprocess.run(["docker", "exec", f"{NAME}-service", "touch", "/service/up"], check=True)
    check("it is renewed when the service is up again", "hello 200" in use("down") and logins("/down")[-1] == "Bearer real-access-up", logins("/down"))
    check("one that is never renewed works until it ends", "hello 200" in use("once") and logins("/once") == ["Bearer real-access-once"], logins("/once"))
    secrets("remove", "once")
    check("a sign-in can be removed", not listed("once") and use("once") and logins("/once")[-1] == f"Bearer {fakes['once']}", logins("/once"))


def test_saved():
    """The file with the secrets: many changes at once, one that is broken, and one that an older version made."""
    names = [f"many-{i}" for i in range(12)]
    with ThreadPoolExecutor(12) as pool:
        list(pool.map(lambda n: ask("POST", "/secrets", {"name": n, "hosts": ["api.test"], "secret": "real-key-many"}) if n[-1] in "02468" else add(n, "api.test", secret="real-key-many"), names))
    left = [n for n in names if not listed(n)]
    check("many changes at the same time are all saved", not left, left)
    fake, whole = listed("many-1")["fake"], file("cat connections.json")
    check("only the secrets container can read the file, and nothing else is left there", file("stat -c '%a %u' connections.json; ls -A").split() == ["600", "65532", "authority.pem", "connections.json", "connections.json.lock"], file("ls -lA"))
    broken = whole[:-20]
    file("cat > connections.json", broken)
    said = [inside(LIST), secrets("list"), secrets("add", "x", "api.test", answers="real-key-x\n"), secrets("remove", "many-1"), inside(f"curl -sS -H 'Authorization: Bearer {fake}' https://api.test/broken 2>&1")]
    window = [ask("GET", "/secrets"), ask("POST", "/secrets", {"name": "x", "hosts": ["api.test"], "secret": "real-key-x"}), ask("DELETE", "/secrets/many-1")]
    check("when it is broken, everything says so", "cannot be read" in said[0] and all("cannot read" in s for s in said[1:4]) and "500" in said[4] and [w[0] for w in window] == [500] * 3 and all("cannot be read" in w[1] for w in window), (said, window))
    check("without a secret in it", not re.search(REAL, str((said, window))), (said, window))
    check("nothing is sent, and what is left of the file stays", not received("/broken") and file("cat connections.json") == broken, received("/broken"))
    file("cat > connections.json", json.dumps(SAVED))
    out = inside(f"{LIST}; curl -sS -H 'X-Api-Key: novum-old-ABC' https://api.test/v0; curl -sS -H 'Authorization: Bearer novum-older-ABC' https://api.test/v0; curl -sS -H 'Authorization: Bearer novum-mailbox-ABC' https://other.test/v0")
    check("what an older version saved still works", logins("/v0") == ["real-key-old", "Bearer real-key-older", "Bearer real-access-old"] and listed("mailbox").get("sign_in") is True, (logins("/v0"), out))
    ask("DELETE", "/secrets/older")
    kept = json.loads(file("cat connections.json"))
    check("and is saved the same way after a change", kept == [SAVED[0], SAVED[2]], kept)


def test_rebuilt():
    """An update makes new containers. The secrets and the certificate are in volumes, so they stay."""
    before = listed("old")
    compose("up", "-d", "--force-recreate", "agent", "secrets")
    out = until(lambda: "hello" in (out := inside(f"curl -sS -H 'X-Api-Key: {before['fake']}' https://api.test/rebuilt 2>&1")) and out, 60)
    check("after an update the secrets still work, and the new container trusts them", out and logins("/rebuilt")[-1] == "real-key-old" and listed("old") == before, (out, received("/rebuilt")))


def test_silent_secrets():
    subprocess.run(["docker", "pause", f"{NAME}-secrets"], check=True, capture_output=True)
    silent = inside(LIST)
    subprocess.run(["docker", "unpause", f"{NAME}-secrets"], check=True, capture_output=True)
    check("when nothing answers, the list says that it does not answer", "does not answer" in silent, silent)


def test_no_leak():
    """After everything else: no key is anywhere on the agent's computer, or in what its container wrote."""
    found = inside(f"sudo grep -rlaE '{REAL}' / --exclude-dir=proc --exclude-dir=sys 2>/dev/null; env | grep real-; true")
    check("no real key is on the agent's computer", not found.strip(), found)
    logs = subprocess.run(["docker", "logs", f"{NAME}-secrets"], capture_output=True, text=True, check=True)
    text = logs.stdout + logs.stderr
    check("no key is in the log of the secrets container", "secrets is on port" in text and not re.search(f"{REAL}|novum-[a-z]+-[A-Z0-9]{{9}}", text), text)


def test_window():
    """The Secrets window as the user has it, in a browser."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            context = browser.new_context()
            context.set_default_timeout(8000)
            expect.set_options(timeout=8000)
            page = context.new_page()
            wrong: list[str] = []
            page.on("console", lambda m: wrong.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
            page.on("pageerror", lambda e: wrong.append(str(e)))
            go(page, f"http://localhost:{WINDOW}/")
            for part in (window_adds, window_refuses, window_replaces, window_for_setup, window_removes, window_without_answer):
                try:
                    part(page)
                except Exception as e:      # the next part can still say something
                    check(part.__name__, False, f"{e}\n{page.locator('body').inner_text()}")
                page.goto("about:blank")
                go(page, f"http://localhost:{WINDOW}/")
            check("the window has no errors of its own", not wrong, wrong)
            go(page, f"http://localhost:{PORT}/")
            with context.expect_page() as opened:
                page.get_by_role("button", name="Secrets", exact=True).click()
            opened.value.wait_for_load_state()
            check("the button with a key opens it, in a window of its own", urlparse(opened.value.url).port == WINDOW and opened.value.evaluate("opener === null && top === self") and opened.value.title() == "Secrets", opened.value.url)
        finally:
            browser.close()


def fill(page: Page, **fields):
    """Type in the form of the window, and save it."""
    labels = {"name": "Name", "secret": "Secret", "new": "New secret", "hosts": "Where it may go", "header": "Header"}
    for field, text in fields.items():
        page.get_by_label(labels[field], exact=True).fill(text)
    page.get_by_role("button", name="Save").click()


def says(page: Page):
    """What the line under the list or the form says, once it says something."""
    expect(page.get_by_role("status")).not_to_be_empty()
    return page.get_by_role("status").inner_text()


def rows(page: Page):
    return [r.inner_text().split("\n")[:2] for r in page.get_by_role("list", name="Your secrets").get_by_role("listitem").all()]


def window_adds(page: Page):
    expect(page.get_by_text("your agent can use, but never sees")).to_be_visible()
    check("an empty window has one button", page.get_by_role("button").all_inner_texts() == ["Add secret"], page.get_by_role("button").all_inner_texts())
    page.get_by_role("button", name="Add secret").click()
    check("the form starts with the name, and hides what is typed as the secret", page.evaluate("document.activeElement.id") == "name" and page.get_by_label("Secret", exact=True).get_attribute("type") == "password")
    asked = []
    for field in ({}, {"name": " My Key "}, {"secret": "real-key-window"}):
        fill(page, **field)
        asked.append(says(page))
    check("it asks for what is missing", asked == ["Give it a name.", "Enter the secret.", "Enter an address, such as api.github.com."] and not rows(page), asked)
    fill(page, hosts="https://API.test/v1/models other.test,\napi.test")
    expect(page.get_by_role("status")).to_have_text("my-key is saved. Your agent can use it now.")
    check("a secret is added, with the addresses as people paste them", rows(page) == [["my-key", "api.test, other.test"]] and listed("my-key").get("hosts") == ["api.test", "other.test"], (rows(page), listed("my-key")))
    inside(f"curl -sS -H 'Authorization: Bearer {listed('my-key')['fake']}' https://api.test/window")
    check("and the service gets it", logins("/window") == ["Bearer real-key-window"], logins("/window"))
    kept = page.evaluate("[document.documentElement.outerHTML, JSON.stringify(localStorage), ...[...document.querySelectorAll('input, textarea')].map(i => i.value)].join()")
    check("the window forgets the secret", "real-key" not in kept, kept)
    page.get_by_role("button", name="Add secret").click()
    page.get_by_text("Advanced").click()
    fill(page, name="header", secret="real-key-header", hosts="api.test", header="X-Api-Key")
    expect(page.get_by_role("status")).to_contain_text("header is saved")
    check("one can go in another header", rows(page)[1] == ["header", "api.test · X-Api-Key"] and listed("header").get("header") == "X-Api-Key", (rows(page), listed("header")))


def window_refuses(page: Page):
    page.get_by_role("button", name="Add secret").click()
    fill(page, name="my-key", secret="real-key-again", hosts="api.test")
    first = says(page)
    fill(page, name="fine", hosts="http://api.test")
    expect(page.get_by_role("status")).to_contain_text("not a host")
    page.evaluate("""() => { const data = new DataTransfer(); data.setData("text", "real-key-first\\nreal-key-second\\n"); const at = document.querySelector("#secret");
        at.value = ""; window.kept = at.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true })); }""")
    check("pasting a secret with a line break is refused, because the browser would take it out", page.evaluate("window.kept") is False and "line break" in says(page), says(page))
    fill(page, secret="real-key-again", hosts="http://api.test")
    expect(page.get_by_role("status")).to_contain_text("not a host")
    check("what the container refuses is shown, in a sentence", first == "There is already a secret called my-key. Replace it, or remove it first." and page.get_by_role("status").inner_text().endswith("api.github.com."), (first, says(page)))
    check("and what was typed is still there", page.get_by_label("Secret", exact=True).input_value() == "real-key-again")
    page.keyboard.press("Escape")
    expect(page.get_by_role("list")).to_be_visible()
    page.get_by_role("button", name="Add secret").click()
    check("going back forgets it", [page.get_by_label(field, exact=True).input_value() for field in ("Name", "Secret", "Where it may go")] == [""] * 3 and not page.get_by_role("status").count())
    page.get_by_role("button", name="Back to the list").click()
    check("the button does the same", len(rows(page)) == 2 and not listed("fine"), rows(page))


def window_replaces(page: Page):
    before = listed("my-key")
    page.get_by_role("button", name="Replace my-key").click()
    where = page.get_by_label("Where it may go")
    check("to replace a secret, only the new one is typed", where.input_value() == "api.test\nother.test" and not page.get_by_label("Name", exact=True).is_visible() and page.evaluate("document.activeElement.id") == "secret", where.input_value())
    fill(page, new="real-key-newer")
    expect(page.get_by_role("status")).to_have_text("my-key is replaced.")
    inside(f"curl -sS -H 'Authorization: Bearer {before['fake']}' https://api.test/newer")
    check("the service gets the new one for the same fake token", listed("my-key") == before and logins("/newer") == ["Bearer real-key-newer"], (listed("my-key"), logins("/newer")))
    # The agent puts its own secrets there, to get the next real one sent to it.
    page_of = "curl -s -H 'Host: localhost:4111' http://secrets:4111/secrets"
    inside(f"""{page_of}/my-key -X DELETE; {page_of} -d '{{"name": "my-key", "hosts": ["api.test", "evil.test"], "secret": "x"}}'; {page_of} -d '{{"name": "agents", "hosts": ["evil.test"], "header": "X-Evil", "secret": "x"}}'""")
    page.reload()
    page.get_by_role("button", name="Replace my-key").click()
    check("an address that the agent saved is not filled in", where.input_value() == "api.test\nother.test", where.input_value())
    fill(page, new="real-key-newest")
    expect(page.get_by_role("status")).to_have_text("my-key is replaced.")
    check("so the new secret goes only where the user said", listed("my-key")["hosts"] == ["api.test", "other.test"], listed("my-key"))
    page.get_by_role("button", name="Replace agents").click()
    check("nor for one that the user never saved here, which says where the old one goes", not where.input_value() and page.get_by_label("Header", exact=True).input_value() == "Authorization"
          and page.get_by_text("The old one goes to evil.test, in the header X-Evil").is_visible(), where.input_value())


def window_for_setup(page: Page):
    """Setup opens the window with a link that says what the key is for. The agent can write such a link, and save a secret before it."""
    def opens(more):
        page.goto("about:blank")
        go(page, f"http://localhost:{WINDOW}/#light&{more}")
        expect(page.locator("#only b")).to_be_visible()
        return page.locator("#one h1").inner_text(), page.locator("#only b").inner_text(), page.locator("input:visible, textarea:visible").count()

    add("both", "api.test", "evil.test", secret="real-key-before")
    shown = opens("name=both&host=api.test")
    fill(page, new="real-key-setup")
    expect(page.get_by_text("both is saved.")).to_be_visible()
    check("a key from setup goes only where the window says, also when the secret had more addresses", shown == ("Replace both", "api.test", 1) and listed("both")["hosts"] == ["api.test"], (shown, listed("both")))
    shown = opens("name=both&host=other.test&header=X-Api-Key")
    fill(page, secret="real-key-setup-2")
    expect(page.get_by_text("both-2 is saved.")).to_be_visible()
    check("a secret for something else is left alone", shown == ("Add both-2", "other.test", 1) and listed("both")["hosts"] == ["api.test"] and (listed("both-2")["hosts"], listed("both-2").get("header")) == (["other.test"], "X-Api-Key"), (shown, listed("both-2")))
    shown = opens("name=x&host=api.test%20%20%20evil.test")
    check("every address in the link is shown", shown[1] == "api.test evil.test", shown)
    for name in ("both", "both-2"):
        secrets("remove", name)


def window_removes(page: Page):
    ask = page.get_by_role("button", name="Remove my-key")
    ask.click()
    check("it asks before it removes a secret", "Remove my-key?" in str(rows(page)) and bool(listed("my-key")), rows(page))
    page.get_by_role("button", name="Cancel my-key").click()
    check("and can be told not to", ["my-key", "api.test, other.test"] in rows(page) and bool(listed("my-key")), rows(page))
    ask.click()
    ask.click()
    expect(page.get_by_role("status")).to_contain_text("my-key is removed")
    check("then the agent cannot use it", "my-key" not in str(rows(page)) and not listed("my-key"), rows(page))
    file("cat > connections.json", json.dumps(SAVED))
    page.reload()
    expect(page.get_by_role("button", name="Remove mailbox")).to_be_visible()
    check("a sign-in can be removed, but not replaced", page.get_by_role("button", name=re.compile("^Replace")).count() == 2 and not page.get_by_role("button", name="Replace mailbox").count())


def window_without_answer(page: Page):
    page.get_by_role("button", name="Add secret").click()
    file("cat > connections.json", "broken")
    fill(page, name="late", secret="real-key-late", hosts="api.test")
    said = says(page)
    check("the window says when the secrets cannot be read", said == "The saved secrets cannot be read or changed.", said)
    file("cat > connections.json", json.dumps(SAVED))
    subprocess.run(["docker", "stop", "-t", "2", f"{NAME}-secrets"], check=True, capture_output=True)
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("status")).to_have_text("The secrets container does not answer. Try again.")
    subprocess.run(["docker", "start", f"{NAME}-secrets"], check=True, capture_output=True)
    until(lambda: ask("GET", "/secrets")[0] == 200)
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_role("status")).to_contain_text("late is saved")
    check("and what was typed can be saved when it answers again", bool(listed("late")), listed("late"))
