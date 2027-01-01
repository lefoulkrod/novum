"""Tests repairs: apps and a Chat that really break, and a fake model that repairs them as it is told. See repair() in fakes.py."""
import json
import re

from harness import (
    PORT,
    chat,
    check,
    connecting,
    finish,
    inside,
    outputs,
    problems,
    say,
    until,
    web,
)
from playwright.sync_api import expect, sync_playwright

WEATHER = '''#!/usr/bin/env python3
import http.server, os, socketserver
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b"39 degrees")
    def address_string(self): return ""
Servr(os.environ["NOVUM_SOCKET"], H).serve_forever()
'''
FIX = "sed -i 's/^Servr/socketserver.UnixStreamServer/' /home/agent/apps/Weather/start"
FIXED = "log --fixed $(/novum/bin/python3 -c \"import json; print(next(p['id'] for p in json.load(open('/run/novum/problems.json')) if p['in'] == 'apps/{}'))\")"
ASK = "The service does not take your key any more. Should I use a free one?\n> Yes, switch\n> I have a new key"
DATA = "/home/agent/apps/repair/data"


def plan(**turns):
    """What the fake model does for each app: [[commands, what it says], ...], one for each message to it."""
    inside(f"cat > /tmp/repair.new <<'EOF_PLAN'\n{json.dumps({f'he {name} app is broken': t for name, t in turns.items()})}\nEOF_PLAN\nmv /tmp/repair.new /tmp/repair.json")


def box():
    return json.loads(web("/api/views")[1])["repair"]


def shown(fits, wait):
    """Waits for a box that fits. It can change or go away at any moment, so ask for it once and look at that."""
    return until(lambda: (now := box()) and fits(now) and now, wait)


def answer(what, text):
    return web("/apps/repair/api/say", {"what": f"apps/{what}", "text": text})[0]


def app(name, script):
    inside(f"mkdir -p /home/agent/apps/{name}; cat > /home/agent/apps/{name}/start <<'EOF_START'\n{script}\nEOF_START\nchmod +x /home/agent/apps/{name}/start")


def test_repair():
    plan(Weather=[[[["sleep 1; " + FIX, 10, "Correct it"], ["sleep 5", 20, "See if it stays"]], "A name was misspelled.\n\nIt is right now."]], Calm=[[[FIXED.format("Calm")], "It runs without its pictures. Should I put them back?\n> Yes\n> No"], [["true", ["sleep 15; echo end", 1]], "They are back."]])
    say("busy", ["touch /tmp/busy; sleep 13", 60])
    app("Weather", WEATHER)
    inside("echo hers > /home/agent/tools/ls; chmod +x /home/agent/tools/ls; mkdir -p /home/agent/apps/Weather/data; echo mine > /home/agent/apps/Weather/data/x; mkdir -p /home/agent/apps/repair; printf '#!/bin/sh\\ntouch /tmp/not-mine\\n' > /home/agent/apps/repair/start; chmod +x /home/agent/apps/repair/start")
    until(lambda: "failed 3 times" in problems().get("apps/Weather/start", ""))
    check("nothing is repaired while a chat works, because that can be repairing it", not until(lambda: "Weather" in inside(f"cat {DATA}/now.json"), 5) and "busy" in inside("ls /tmp"))
    finish("busy", 20)
    check("then it is repaired, and Chat knows it", until(lambda: json.loads(inside(f"cat {DATA}/now.json"))["working"] == ["apps/Weather"], 15), inside(f"cat {DATA}/now.json"))
    check("it works again", until(lambda: web("/apps/Weather/api/")[1] == "39 degrees", 15) and "apps/Weather/start" not in problems(), problems())
    check("without a word on the page", box() is None, box())
    check("the file is kept as it was, but not what the app saved", "Servr" in inside(f"cat {DATA}/before/apps/Weather/start") and "data" not in inside(f"ls {DATA}/before/apps/Weather"))
    check("the log says what was done", until(lambda: "apps/Weather works again. A name was misspelled. It is right now.\n" in inside("cat /run/novum/logs/repair.log"), 15), inside("cat /run/novum/logs/repair.log"))
    check("the agent cannot have a version of its own of it", "not-mine" not in inside("ls /tmp"))
    check("its chat is not one of the user's", {c["id"] for c in json.loads(web("/apps/Chat/api/chats")[1])} == {"busy"})
    first = inside(f"head -n 1 {DATA}/chats/*.jsonl")
    check("it is told what is wrong, and where the files are", "NameError" in first and f"{DATA}/before/apps/Weather" in first, first)
    app("Calm", "#!/bin/sh\nlog --problem 'the pictures are too large'; exec sleep 9999")
    asked = shown(lambda b: b["answers"], 30)
    check("a question is not lost when nothing is wrong any more", asked and asked["title"] == "Novum has a question about the Calm app" and not problems() and not until(lambda: box() != asked, 3), (asked, box()))
    check("it is done after the answer", answer("Calm", "Yes") == 200 and shown(lambda b: b["title"] == "The Calm app works again" and b["says"] == "They are back.", 10), box())
    inside("rm /home/agent/tools/ls")


def test_long_chat():
    plan(Chat=[[["sed -i 's/\"for\": \"both\"/\"for\": \"user\"/' /home/agent/apps/Chat/data/chats/long.jsonl; echo '{\"role\": \"system\", \"from\": {\"app\": \"Chat\"}, \"content\": \"They printed something large.\", \"for\": \"both\"}' >> /home/agent/apps/Chat/data/chats/long.jsonl; curl -s --json '{}' http://localhost:4100/apps/Chat/api/chats/long/retry"], "I made room in a chat."]])
    say("long", "echo TOO-BIG")
    check("a chat that is too long gets room and goes on by itself", until(lambda: chat("long")["messages"][-1]["content"] == "done" and not chat("long")["error"], 30) and until(lambda: box() is None, 15), chat("long"))


def test_question():
    plan(Key=[[["true"], ASK], [["sleep 2; " + FIXED.format("Key")], "It uses the free one."]],
         Hard=[[["true"], "I changed something."], [["true"], "I tried something else."], [["true"], "That is all I know."], [["rm -r /home/agent/apps/Hard/start"], "It is off."]])
    app("Key", "#!/bin/sh\nlog --problem 'the key was rejected'; exec sleep 9999")
    app("Hard", "#!/bin/sh\necho no; exit 1")
    asked = shown(lambda b: b["answers"], 60)
    check("a question is on the page at once, with answers to press", asked and asked["title"] == "Novum has a question about the Key app" and asked["says"] == ASK.split("\n")[0] and asked["answers"] == ["Yes, switch", "I have a new key"], asked)
    check("nobody can answer what was not asked", answer("Weather", "x") == 404 and answer("Key", "") == 404)
    with sync_playwright() as p:
        page = p.chromium.launch().new_page()
        wrong: list[str] = []
        page.on("pageerror", lambda e: wrong.append(str(e)))
        page.goto(f"http://localhost:{PORT}/")
        place = page.locator("#repair")
        expect(place).to_contain_text("Something in it went wrong", timeout=15000)
        page.get_by_role("button", name="More", exact=True).click()
        expect(place).to_contain_text("the key was rejected")
        expect(place.get_by_placeholder("Say something about this")).to_be_visible()
        place.get_by_role("button", name="Yes, switch").click()
        expect(place).to_contain_text("OK, I'm on it.")
        check("whoever answers sees that it was heard", box()["asked"] == "Yes, switch" and box()["title"] == "Novum is repairing the Key app", box())
        check("the answer is used", until(lambda: "apps/Key" not in problems(), 10), problems())
        expect(place).to_contain_text("The Key app works again")
        expect(place).to_contain_text("It uses the free one.")
        check("and the box about it goes away", until(lambda: (box() or {}).get("what") != "apps/Key", 20), box())
        expect(place).to_contain_text("Novum could not repair the Hard app", timeout=90000)
        check("after three tries it stops, and says so", box()["answers"] == ["Try again"] and box()["says"] == "That is all I know.", box())
        chats = inside(f"grep -h 'It is not repaired' {DATA}/chats/*.jsonl | wc -l").strip()
        check("each time it was told that it did not help", chats == "2", chats)
        place.get_by_role("button", name="Hide").click()
        expect(place).to_be_hidden()
        check("the user can still say what to do", answer("Hard", "Turn it off") == 200 and until(lambda: "apps/Hard/start" not in problems(), 15), problems())
        check("the page has no errors", not wrong, wrong)


def test_broken_chat():
    plan(Chat=[[["pkill -KILL -f built-in/apps/Chat/main.py"], "It hung, so I started it again."]])
    inside("pkill -STOP -f built-in/apps/Chat/main.py")
    seen = until(box, 90)
    check("a Chat that hangs is seen", seen and seen["title"] == "Novum is repairing the Chat app", seen)
    check("and started again", until(lambda: web("/apps/Chat/api/chats")[0] == 200, 20) and until(lambda: box() is None, 30), box())
    plan(Chat=[[["sleep 3", "cd /home/agent/apps/Chat && mkdir /home/agent/old-chat && find . -mindepth 1 -maxdepth 1 ! -name data -exec mv {} /home/agent/old-chat/ ';'"], "I put the built-in Chat back."]])
    say("mine", "echo one")
    finish("mine")
    inside("mkdir -p /home/agent/apps/Chat && cp -r /core/built-in/apps/Chat/. /home/agent/apps/Chat/ && echo 'raise SystemExit(1)' > /home/agent/apps/Chat/chat/__init__.py; echo 'exit 1' > /home/agent/.profile; printf '#!/bin/sh\\nexit 1\\n' > /home/agent/tools/shell; chmod +x /home/agent/tools/shell; rm -f /home/agent/apps/Chat/start.x; touch /home/agent/apps/Chat/start")
    seen = shown(lambda b: b["what"] == "apps/Chat", 30)
    check("when Chat does not run, the page says at once that novum repairs it", seen and seen["title"] == "Novum is repairing the Chat app" and seen["happened"] == "It stopped working", seen)
    check("it is repaired, also when the agent's shell and profile are broken", until(lambda: web("/apps/Chat/api/chats")[0] == 200, 30), problems())
    check("with the chats that were there", '"id": "mine"' in web("/apps/Chat/api/chats")[1])
    check("then the page is quiet again", until(lambda: box() is None, 15), box())
    say("mine", "echo two", "echo three")
    said = outputs("mine")
    check("a shell of its own that does not work is replaced by the built-in one", said[-1].startswith("three") and "The built-in one runs until you change it" in said[-2], said)
    check("and so is a profile that ends the shell", "/home/agent/.profile ended the shell" in said[-1], said)
    inside("rm /home/agent/.profile /home/agent/tools/shell; rm -r /home/agent/old-chat")
    say("mine", "echo four")
    finish("mine")
    check("and that is no problem any more when its own is gone", not problems(), problems())


def test_no_answer():
    app("Weather", WEATHER)
    waits = shown(lambda b: b["model"], 90)
    check("without a model, the page still says what is broken", waits and waits["title"] == "Novum cannot repair the Weather app yet" and waits["model"] and "NameError" in waits["wrong"], waits)
    inside("mkdir -p /home/agent/apps/Providers; cp -r /core/built-in/apps/Providers/. /home/agent/apps/Providers/; echo '<title>Model providers</title>' > /home/agent/apps/Providers/views/main.html")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"http://localhost:{PORT}/")
        again = page.locator("#repair").get_by_role("button", name="Use the built-in Model providers")
        again.click()
        expect(again).to_be_hidden()
        page.locator("#repair").get_by_role("button", name="Choose a model").click()
        expect(page.frame_locator("iframe[src*='Providers/views/main']").get_by_role("heading", name="Model providers")).to_be_visible()
        check("the user can pick one also when the agent's own Model providers is broken", True)
        browser.close()
    web("/api/only-built-in", {"yes": False})
    inside("rm -r /home/agent/apps/Providers")
    plan(Weather=[[[FIX], "A name was misspelled."]])
    inside("cp /core/built-in/providers/ollama /home/agent/providers/mine")
    connecting("connect", "mine", "http://127.0.0.1:9999")
    r = connecting("pick", "mine", "fake")
    check("a model that the user picks in Model providers is for repairs too", r["problem"] is None and json.loads(inside(f"cat {DATA}/model.json"))["provider"] == "mine", r)
    check("and it goes on with that at once", until(lambda: web("/apps/Weather/api/")[1] == "39 degrees", 15) and until(lambda: box() is None, 15), box())
    check("what a chat uses does not change that", re.search("mine", inside("cat /home/agent/model.json")) and web("/apps/Chat/api/chats/nothing-yet/about", {"provider": "ollama", "model": "fake"})[0] == 200 and "mine" in inside(f"cat {DATA}/model.json"))
