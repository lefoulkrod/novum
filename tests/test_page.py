"""Tests the page: its views, layout, looks and spaces."""
import json
import re
import subprocess

from harness import (
    NAME,
    PORT,
    VIEWS,
    blank,
    call,
    chat,
    check,
    finish,
    inside,
    problems,
    requests,
    say,
    until,
    web,
)
from playwright.sync_api import expect, sync_playwright


def test_views():
    check("a new agent has no copy of what novum comes with", "Chat" in blank and not {"look", "ollama", "start", "views"} & {*blank}, blank)
    inside('''cd /home/agent/apps; mkdir -p "To do/views" "To do/data" empty two/views; echo "<title>First &amp; best</title>" > two/views/a.html; echo b > two/views/b.html; echo '<p>hello' > "To do/views/main.html"; echo '{"a": 1}' > "To do/data/items.json"
echo secret > /home/agent/apps/secret.json''')
    def listed():
        return json.loads(web("/api/views")[1])
    found = {v["name"]: v for v in listed()["views"] if v["app"] not in ("Chat", "Providers")}
    check("views are listed", found["To do/main"]["page"] == "views/main.html" and not found["To do/main"]["problem"], found)
    check("an app with nothing in it is reported", found["empty"]["problem"] and until(lambda: "it needs" in problems().get("apps/empty", "")), found)
    check("an app can have more views, with titles of their own", {n: (v["title"], v["page"]) for n, v in found.items() if v["app"] == "two"} == {"two/a": ("First & best", "views/a.html"), "two/b": ("two/b", "views/b.html")}, found)
    path = "/apps/To%20do/"
    check("a view is served on its own port", "hello" in web(path + "views/main.html", port=VIEWS)[1] and "const novum" in web("/novum.js", port=VIEWS)[1] and web(path + "views/main.html")[0] == 404 and web(path, port=VIEWS)[0] == 404)
    check("a view's data can be read", json.loads(web(path + "data/items.json", port=VIEWS)[1]) == {"a": 1})
    check("and saved", web(path + "data/items.json", ["é"], port=VIEWS)[0] == 200 and inside("cat '/home/agent/apps/To do/data/items.json'").split() == ["[", '"é"', "]"], inside("ls -la '/home/agent/apps/To do'"))
    check("only data files can be saved", all(web(p, "x", port=VIEWS)[0] in (400, 404) for p in (path + "views/main.html", path + "x.json", path + "data/..%2fx.json", path + "..%2fx.json", "/apps/../x.json", "/apps/nope/x.json")) and inside("cat '/home/agent/apps/To do/views/main.html'; ls /home/agent/x.json /home/agent/apps/x.json").count("No such") == 2 and "hello" in inside("cat '/home/agent/apps/To do/views/main.html'"))
    check("files outside a view are not served", all(web(p, port=VIEWS)[0] == 404 for p in (path + "..%2fsecret.json", "/../layout.json", "/apps/../layout.json", "/apps/%2e%2e/layout.json", "/apps/secret.json", "/", "/api/nothing")))
    check("a view can use the chats", web("/apps/Chat/api/chats", port=VIEWS)[0] == 200)
    check("Chat's views come from there too, and none from the page's port", "<title>Chat" in web("/apps/Chat/views/chat.html", port=VIEWS)[1] and web("/apps/Chat/views/chat.html")[0] == 404 and web("/apps/Chat/../../server/main.py", port=VIEWS)[0] == 404)
    check("an error inside a view is reported", web("/api/problems", {"view": "To do/main", "problem": "x is not defined"}, port=VIEWS)[0] == 200 and problems().get("apps/To do/main in the browser") == "x is not defined", problems())
    def was():
        return next(v["changed"] for v in listed()["views"] if v["name"] == "To do/main")
    before = was()
    inside("echo 1 > '/home/agent/apps/To do/data/other.js'")
    check("new data does not load a view again", was() == before)
    inside("mkdir '/home/agent/apps/To do/js'; echo 1 > '/home/agent/apps/To do/js/a.js'")
    check("a changed file does", was() != before)
    check("the error is forgotten then", until(lambda: "apps/To do/main in the browser" not in problems()), problems())
    check("other websites cannot post", web("/apps/Chat/api/chats/evil", {"role": "user", "content": "x"}, "text/plain")[0] in (400, 502) and web(path + "data/items.json", "x", "text/plain", VIEWS)[0] == 400)      # 502 if Chat hangs up before it is sent all


def test_layout():
    def now():
        return json.loads(web("/api/views")[1])
    first = now()
    def tabs():
        return [p["tabs"] for p in now()["layout"]["spaces"][0]["docked"]["row"]]
    names = tabs()
    check("the first layout has the history and the chat", names == [["Chat/history"], ["Chat/chat"]] and "Chat/history" in inside("cat /home/agent/layout.json"), first)
    place = {"spaces": [{"name": "Main", "docked": {"tabs": ["Chat/chat"]}, "windows": [{"tabs": ["Chat/history"], "left": 10}]}, {"name": "Play", "pinned": True, "docked": {"tabs": ["Chat/chat"]}}], "space": "Play", "closed": []}
    check("the page can save a layout", web("/api/layout", {"layout": place, "version": first["version"]})[0] == 200 and now()["layout"] == place, now())
    check("but not over a change it has not seen", web("/api/layout", {"layout": place, "version": "1"})[0] == 409)
    inside("""echo '{"spaces": [{"name": "Main", "docked": {"row": [{"tabs": ["Chat/chat"], "size": 2, "mine": 1}]}, "fill": "Notes"}], "mine": 2}' > /home/agent/layout.json""")
    check("extra keys in a layout are left to the page", now()["layout"]["mine"] == 2 and not now()["problem"], now())
    spaces = ["", '{"name": "a"}', '{"windows": []}', '{"name": "", "windows": []}', '{"name": "a", "windows": []}, {"name": "a", "windows": []}', *(f'{{"name": "a", {s}}}' for s in ('"docked": {"row": [5]}', '"docked": {"tabs": "Chat"}', '"docked": {"tabs": ["a"], "size": "big"}', '"windows": {}', '"docked": NaN'))]
    good = '{"spaces": [{"name": "a", "windows": []}], '
    unusable = ["[]", "{}", '{"docked": {"tabs": ["Chat/chat"]}}', *(f'{{"spaces": [{s}]}}' for s in spaces), good + '"closed": 1}', good + '"header": 1}', '{"spaces":' + "[" * 100000, '{"spaces":']
    check("one that cannot be used is reported", all(inside(f"cat > /home/agent/layout.json <<'X'\n{u}\nX") == "" and now()["layout"] is None and now()["problem"] for u in unusable))
    inside("echo 'body { color: red }' > /home/agent/style.css")
    parts = re.findall(r'(?:src|href)="(/[^"]+)"', web("/")[1])
    for part in parts:        # the modules that each file names are found on the way
        parts += [p for p in (f"/windows/{name}" for name in re.findall(r'^import .* from "\./([^"]+)"', web(part)[1], re.M)) if p not in parts]
    check("every file of the page is there, and nothing else of the core", "/windows/sync.js" in parts and all(web(p)[0] == 200 for p in parts) and web("/windows/../../server/main.py")[0] == web("/windows/")[0] == 404, parts)
    check("the page gets the agent's style", now()["style"] and "red" in web("/style.css")[1])
    check("a broken layout file is reported", now()["layout"] is None and "cannot be read" in now()["problem"], now())
    until(lambda: "/home/agent/layout.json" in problems())
    say("layout", "true")
    finish("layout")
    check("and the agent is told", "layout.json" in requests("layout")[-1][-1]["content"], requests("layout")[-1][-1])
    check("reset works on a broken file", web("/api/layout/reset", {})[0] == 200 and tabs() == names and not now()["problem"], now())
    check("and turns the style off", now()["style"] is None and web("/style.css")[0] == 404)
    check("both are kept", "spaces" in inside("cat /home/agent/layout.old.json") and "red" in inside("cat /home/agent/style.old.css"))
    inside("echo 'body { color: blue }' > /home/agent/style.css")
    web("/api/layout/reset", {})
    check("a reset can be undone", web("/api/layout/undo", {})[0] == 200 and "blue" in web("/style.css")[1] and web("/api/layout/undo", {})[0] == 409)
    styled = "/* :root { color-scheme: x } */\n:root {\n  --gap: 1px;   /* mine */\n}\n@media print { :root { color-scheme: light } }"
    inside(f"cat > /home/agent/style.css <<'X'\n{styled}\nX")
    check("the user can make it dark", web("/api/scheme", {"scheme": "dark"})[0] == 200 and "{\n  color-scheme: dark;\n  --gap: 1px;" in web("/style.css")[1] and inside("stat -c %U /home/agent/style.css") == "agent\n", web("/style.css")[1])
    check("then light, and as the screen is, and the rest stays", web("/api/scheme", {"scheme": "light"})[0] == 200 and "color-scheme: dark" not in web("/style.css")[1] and web("/api/scheme", {"scheme": None})[0] == 200 and web("/style.css")[1] == styled + "\n", web("/style.css")[1])
    inside("rm /home/agent/style.css")
    check("without a style there is one only while it is needed", web("/api/scheme", {"scheme": "dark"})[0] == 200 and "dark" in web("/style.css")[1] and web("/api/scheme", {"scheme": None})[0] == 200 and now()["style"] is None)
    check("nothing else can be set", web("/api/scheme", {"scheme": "red; }"})[0] == 400 and now()["style"] is None)
    check("other websites cannot reset", web("/api/layout/reset", {}, "text/plain")[0] == 400)


def test_links():
    """A view opens another one at something, and tells the open ones what happened."""
    inside("""mkdir -p /home/agent/apps/Plants/views; cd /home/agent/apps/Plants/views
        echo '<title>List</title><script src="/novum.js"></script><p></p><script>novum.listen("Plants/watered", v => document.querySelector("p").textContent = v)</script>' > list.html
        echo '<title>One</title><script src="/novum.js"></script><p></p><i></i><script>novum.follow(() => location.hash, v => document.querySelector("p").textContent = v)
            novum.listen("Plants/watered", v => document.querySelector("i").textContent += v.name)</script>' > one.html""")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"http://localhost:{PORT}/")
        one = page.frame_locator("iframe[src*='Plants/views/one']")
        expect(page.frame_locator("iframe[src*='Chat/views/chat']").locator("#main textarea")).to_be_visible()
        tell = next(f for f in page.frames if "Chat/views/chat" in f.url)
        tell.evaluate("novum.show('Plants/list')")
        tell.evaluate("novum.show('Plants/one#quince')")
        expect(one.locator("p")).to_have_text("#quince")
        loaded = next(f for f in page.frames if "Plants/views/one" in f.url)
        loaded.evaluate("window.same = true")
        tell.evaluate("novum.show('Plants/one#fig')")
        expect(one.locator("p")).to_have_text("#fig")
        check("a view that is open gets a new link, and does not load again", loaded.evaluate("window.same") is True)
        loaded.evaluate("location.replace('#pear')")
        expect(one.locator("p")).to_have_text("#pear")
        loaded.evaluate("novum.notify('Plants/watered', 'by itself')")
        tell.evaluate("novum.notify('Plants/else', {name: 'no'}); novum.notify('Plants/watered', {name: 'pear'})")
        expect(one.locator("i")).to_have_text("pear")
        check("a view that listens is told, and not what it says itself", one.locator("i").inner_text() == "pear")
        page.reload()
        expect(one.locator("p")).to_have_text("#pear")
        check("the link is still there when the page loads again", True)
        browser.close()
    inside("rm -r /home/agent/apps/Plants")


def test_looks():
    def now():
        return json.loads(web("/api/views")[1])["look"]
    def ids():
        return [look["id"] for look in json.loads(web("/api/looks")[1])]
    ours = ["slate", "forest", "indigo", "plum"]
    looks = json.loads(web("/api/looks")[1])
    tokens = [set(re.findall(r"(--(?:color|shadow)-[\w-]+):", look["css"])) for look in looks]
    check("novum comes with looks, and each sets every color", ids() == ours and tokens[0] and all(t == tokens[0] for t in tokens), looks)
    check("it starts with the first one", now() == {"name": "slate", "picked": False, "version": None} and web("/look.css")[0] == 404, now())
    check("the user can pick one", web("/api/look", {"look": "forest"})[0] == 200 and now()["name"] == "forest" and "Forest" in web("/look.css")[1])
    check("but not one that is not there", web("/api/look", {"look": "../../server/main"})[0] == web("/api/look", {})[0] == 404 and now()["name"] == "forest")
    inside("echo ':root { --color-page: red }' > /home/agent/looks/warm-sand.css; echo '{\"look\": \"warm-sand\"}' > /home/agent/look.json")
    check("the agent can add one and put it on", "warm-sand" in ids() and now()["name"] == "warm-sand" and "red" in web("/look.css")[1], now())
    before = now()["version"]
    inside("echo ':root { --color-page: blue }' > /home/agent/looks/warm-sand.css")
    check("a change of it is seen", now()["version"] != before)
    inside("rm /home/agent/looks/warm-sand.css")
    check("without its file the first one is on, and that is reported", now()["name"] == "slate" and until(lambda: "warm-sand" in problems().get("/home/agent/look.json", "")), problems())
    inside("echo '[' > /home/agent/look.json")
    check("one that cannot be read is reported too", now()["name"] == "slate" and until(lambda: "cannot be read" in problems().get("/home/agent/look.json", "")), problems())
    web("/api/look", {"look": "plum"})
    check("picking one repairs it", now()["name"] == "plum" and until(lambda: "/home/agent/look.json" not in problems()), problems())
    check("a reset turns it off, and can be undone", web("/api/layout/reset", {})[0] == 200 and now()["name"] == "slate" and web("/api/layout/undo", {})[0] == 200 and now()["name"] == "plum")
    web("/api/look", {"look": "slate"})


def test_spaces():
    """The spaces in a browser: the agent makes them in the file, and the user moves between them."""
    def file():
        return json.loads(inside("cat /home/agent/layout.json"))
    def is_at(name):
        check(f"the page and the file are at {name}", until(lambda: file()["space"] == name, 5), file())
    def pick(what, name=""):
        page.keyboard.press("Control+k")
        expect(page.get_by_label("Search", exact=True)).to_be_focused()
        page.keyboard.insert_text(what)
        page.keyboard.press("Enter")
        if name:
            page.keyboard.insert_text(name)
            page.keyboard.press("Enter")
    web("/api/layout/reset", {})
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"http://localhost:{PORT}/")
        ask, find, names = page.frame_locator("iframe[src*='Chat/views/chat']").get_by_label("Message", exact=True), page.locator("#find span"), page.locator("#spaces button")
        ask.fill("half a thought")
        check("with one space the page does not say so", find.inner_text() == "Search" and names.count() == 0)
        talk = {"tabs": ["Chat/chat"]}
        spaces = [{"name": "Work", "pinned": True, "docked": {"row": [talk, {"tabs": ["Chat/history"]}]}}, {"name": "Talk", "docked": talk}]
        inside(f"cat > /home/agent/layout.json <<'X'\n{json.dumps({**file(), 'spaces': spaces, 'space': 'Talk'})}\nX")
        expect(find).to_have_text("Talk")
        expect(names).to_have_text(["Work"])
        page.keyboard.press("Alt+Shift+Digit1")
        expect(names).to_have_class("on")
        expect(page.locator(".tab")).to_have_count(2)
        is_at("Work")
        check("an app in both spaces stays as it was", ask.input_value() == "half a thought")
        pick("")
        is_at("Talk")
        pick("New space", "Work")
        expect(find).to_have_text("Work 2")
        expect(page.locator("#empty")).to_be_visible()
        pick("Rename Work 2", "Play")
        is_at("Play")
        pick("Remove Play")
        is_at("Talk")
        page.get_by_role("button", name="Undo: remove Play").click()
        is_at("Play")
        check("a new space starts empty, and removing it can be undone", [s["name"] for s in file()["spaces"]] == ["Work", "Talk", "Play"] and file()["spaces"][2]["windows"] == [], file())
        browser.close()
    web("/api/layout/reset", {})


def test_history_by_touch():
    """A finger cannot point at a chat, so the buttons of each are behind one that it can see."""
    say("touched", "true")
    finish("touched")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True).new_page()
        page.goto(f"http://localhost:{VIEWS}/apps/Chat/views/history.html")
        row = page.locator("[data-id=touched]")
        expect(row.get_by_role("img", name="Finished, and not opened yet")).to_be_visible()
        expect(row.get_by_role("button", name="Delete", exact=True)).to_be_hidden()
        row.get_by_role("button", name="Rename or delete").tap()
        row.get_by_role("button", name="Delete", exact=True).tap()
        row.get_by_role("button", name="Keep").tap()
        page.get_by_role("button", name="Find in all chats").tap()
        page.get_by_role("textbox", name="Find in all chats").fill("no such words anywhere")
        expect(page.get_by_text("No chat has those words.")).to_be_visible()
        page.get_by_role("button", name="Show all chats").tap()
        expect(row.get_by_role("button", name="Rename or delete")).to_be_visible()
        check("a chat can be deleted with a finger, but not by accident", True)
        page = browser.new_page(viewport={"width": 138, "height": 800})
        page.goto(f"http://localhost:{VIEWS}/apps/Chat/views/history.html")
        row.page.close()
        row = page.locator("[data-id=touched]")
        row.hover()
        expect(row.get_by_role("button", name="Rename or delete")).to_be_visible()
        row.locator(".open").click(timeout=3000)        # in the middle
        check("nor is a chat renamed when it is clicked in a narrow History", row.locator("input").count() == 0)
        browser.close()


def test_search():
    """A chat that is opened from a search is at what was found. History and Chat are two views, and tell each other."""
    long = "\n\n".join(["Nothing in particular."] * 40)
    for text in (f"SAY {long}\n\nCut the **quince** in February.\n\n{long}", "SAY Roses come later."):
        web("/apps/Chat/api/chats/garden", {"role": "user", "content": text})
        finish("garden")
    web("/apps/Chat/api/chats/garden_side_1", {"role": "user", "content": "SAY A folding handsaw.", "side_of": "garden"})
    finish("garden_side_1")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"http://localhost:{PORT}/")
        view, history = page.frame_locator("iframe[src*='Chat/views/chat']"), page.frame_locator("iframe[src*='Chat/views/history']")
        row, box = history.locator("[data-id=garden] .open"), history.get_by_role("textbox", name="Find in all chats")
        row.click()
        expect(view.locator("#main .answer")).to_contain_text("Roses come later.")
        history.get_by_role("button", name="Find in all chats").click()
        box.fill("february QUINCE")
        expect(row.locator("mark")).to_have_count(2)
        row.click()
        found = view.locator("#main .answer").get_by_text("Cut the quince in February.")
        expect(found).to_be_in_viewport()
        check("it goes to an older turn, and shows where the words are", "hit" in (found.get_attribute("class") or ""))
        box.fill("handsaw")
        expect(row.locator("mark")).to_have_text(["handsaw"])        # a list, because there are two until it has looked
        row.click()
        expect(view.locator("#side .answer")).to_contain_text("A folding handsaw.")
        check("what was said in a side question opens that one", True)
        browser.close()


def test_answers():
    """An answer that shows a picture, opens a view and has buttons to answer with."""
    inside("""mkdir -p /home/agent/apps/Shown/views; echo '<title>Shown</title>' > /home/agent/apps/Shown/views/main.html
      echo '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="30"/>' > '/home/agent/my rain.svg'""")
    text = "SAY Look:\n\n![Rain](/home/agent/my rain.svg)\n\n![Lost](/home/agent/lost.png)\n\n![Web](https://example.com/a.png)\n\n[Shown](novum:Shown/main)\n\n[Gone](novum:Gone/main)\n\nMore?\n\n```answers\nSAY yes\n- SAY no\n```"
    web("/apps/Chat/api/chats/shows", {"role": "user", "content": text})
    shows = {a["of"]: a["picture"] for a in finish("shows")["messages"][-1].get("attached", [])}
    inside("rm '/home/agent/my rain.svg'")
    status, _, headers = call("Chat/api/chats/shows/pictures/my%20rain.svg")
    check("a picture in an answer is kept with the chat, and one that is not there is not", [*shows] == ["/home/agent/my rain.svg"] and "/files/shows/" in shows["/home/agent/my rain.svg"] and status == 200 and headers["Content-Type"] == "image/svg+xml", (shows, status))
    check("nothing else can be read that way", {call(f"Chat/api/chats/shows/pictures/{name}")[0] for name in ("lost.png", "..%2f..%2fchats%2fshows.jsonl", "..%2fpics%2fp.png", "..")} == {404})
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"http://localhost:{PORT}/")
        view = page.frame_locator("iframe[src*='Chat/views/chat']")
        page.frame_locator("iframe[src*='Chat/views/history']").get_by_text("SAY Look:", exact=False).first.click()
        picture = view.get_by_role("img", name="Rain")
        expect(picture).to_be_visible()
        check("the picture is on the page", picture.evaluate("async i => { await i.decode(); return i.naturalWidth }") == 40)
        expect(view.get_by_text("there is no picture lost.png")).to_be_visible()
        expect(view.get_by_role("link", name="Web")).to_have_attribute("href", "https://example.com/a.png")
        view.get_by_role("button", name="Gone").click()
        expect(view.get_by_text("Not there any more")).to_be_visible()
        page.get_by_role("button", name="Close Shown", exact=True).click()
        expect(page.locator("iframe[src*='Shown/views/main']")).to_be_hidden()
        view.get_by_role("button", name="Shown").click()
        expect(page.locator("iframe[src*='Shown/views/main']")).to_be_visible()
        no = view.locator(".answers").get_by_text("SAY no", exact=True)
        no.click()
        expect(view.locator("#main .answer")).to_contain_text("no")
        until(lambda: len(chat("shows")["messages"]) == 4)
        check("a button sends its words as the user's message", chat("shows")["messages"][2]["content"] == "SAY no", chat("shows")["messages"][2:])
        view.get_by_label("Message", exact=True).press("Alt+ArrowUp")
        expect(no).to_be_disabled()
        expect(no).to_have_class("picked")
        browser.close()
    check("what the model gets of the chat has only the text", "attached" not in requests("shows")[-1][2], requests("shows")[-1])
    inside("rm -r /home/agent/apps/Shown")


def test_steps():
    """What the agent did, with what the user added on the way."""
    inside("printf '\\211PNG\\r\\n\\032\\n' > /tmp/room.png")
    say("looks", {"look": "/tmp/room.png"}, {"look": "/tmp/attic.png"})
    finish("looks")
    say("steps", ["exit 3", 5, "Try the door"], ["until [ -e /tmp/door ]; do sleep 0.1; done", 20, "Wait for it"], ["echo in", 5, "Go in"])
    until(lambda: len(chat("steps")["messages"]) == 4)       # the second command runs, and goes on in the background until the end of this test
    web("/apps/Chat/api/chats/steps", {"role": "user", "content": "Close it after you"})
    finish("steps")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"http://localhost:{PORT}/")
        view = page.frame_locator("iframe[src*='Chat/views/chat']")
        page.frame_locator("iframe[src*='Chat/views/history']").get_by_text("Try the door").first.click()
        did = view.locator("#main .did")
        expect(did.locator(".added")).to_have_text("Close it after you")
        expect(did.locator("> details > summary")).to_have_text([re.compile(r"Worked for \d+ seconds?2 steps"), re.compile(r"Worked for \d+ seconds?1 step")])
        did.locator("> details > summary").first.click()
        expect(did.locator(".step.command:visible summary")).to_have_text(["Try the doorfailed", "Wait for itin the background"])
        did.get_by_text("Try the door").click()
        expect(did.get_by_text("[exit code 3]")).to_be_visible()
        check("the steps are in two parts, before and after what the user added", True)
        page.frame_locator("iframe[src*='Chat/views/history']").get_by_text("/tmp/attic.png").first.click()
        expect(did.locator("> details > summary")).to_have_count(1)     # the chat before this one had two
        did.locator("> details > summary").click()
        looks = did.locator(".step", has_text="Look at")
        expect(looks.locator("summary")).to_have_text(["Look at room.png", "Look at attic.pngfailed"])
        looks.first.click()
        expect(looks.first.get_by_role("img", name="Picture shown to the agent")).to_be_visible()
        check("a picture that the agent looked at is in the step where it did", True)
        browser.close()
    inside("touch /tmp/door")


def test_going_on():
    """The chat works until all that it runs in the background is done, and goes on in the turn that the user is in."""
    say("goes", ["until [ -e /tmp/goes ]; do sleep 0.1; done", 0, "Get the map"])
    finish("goes")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"http://localhost:{PORT}/")
        view, history = page.frame_locator("iframe[src*='Chat/views/chat']"), page.frame_locator("iframe[src*='Chat/views/history']")
        row = history.locator(".chat", has_text="/tmp/goes")
        row.locator(".open").click()
        waits, stop = view.locator("#main .waits"), view.locator("#main .stop")
        expect(waits).to_have_text("Working")
        expect(stop).to_be_visible()
        expect(row.get_by_role("img", name="Working")).to_be_visible()
        box = view.get_by_label("Message", exact=True)
        box.fill("SAY Three days")
        box.press("Enter")
        expect(view.locator("#main .answer")).to_contain_text("Three days")
        expect(waits).to_be_visible()
        inside("touch /tmp/goes")
        expect(view.locator("#main .earlier")).to_contain_text("Three days")        # the fake model also repeats what plugins say
        expect(waits).to_be_hidden()
        expect(stop).to_be_hidden()
        expect(view.locator("#main .marks button")).to_have_count(2)
        view.locator("#main .did > details > summary").last.click()
        expect(view.locator("#main .step.command:visible .title")).to_have_text("Get the map")
        check("a command that ends later is part of the turn that the user is in", True)
        browser.close()


def test_queue():
    """What the user sends while the agent is busy waits over the field, where they can change it or take it back."""
    inside("""mkdir -p /home/agent/providers; cat > /home/agent/providers/queues <<'EOF'
#!/bin/sh
[ "$1" = --list ] && echo one && exit
[ "$1" = --about ] && echo '{"limit": 1000}' && exit
cat > /dev/null
until [ -e /tmp/queue-on ]; do sleep 0.1; done
echo '{"message": {"role": "assistant", "content": "read"}}'
EOF
chmod +x /home/agent/providers/queues
echo '{"provider": "queues", "model": "one"}' > /home/agent/apps/Chat/data/chats/queue.json""")
    web("/apps/Chat/api/chats/queue", {"role": "user", "content": "Queue up"})
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"http://localhost:{PORT}/")
        view = page.frame_locator("iframe[src*='Chat/views/chat']")
        page.frame_locator("iframe[src*='Chat/views/history']").get_by_text("Queue up").first.click()
        box, queue = view.get_by_label("Message", exact=True), view.locator("#main .queue > div")
        expect(view.locator("#main .asked")).to_contain_text("Queue up")
        for text in ("one", "two"):
            box.fill(text)
            box.press("Enter")
            expect(queue.filter(has_text=text)).to_be_visible()
        late = chat("queue")["waiting"][1]["time"]
        queue.first.get_by_role("button", name="Take this message back").click()
        expect(queue).to_have_text(["two"])
        queue.get_by_role("button", name="Change this message").click()
        expect(queue).to_have_count(0)
        expect(box).to_have_value("two")
        check("nothing waits after the user took it back", chat("queue")["waiting"] == [] and chat("queue")["running"], chat("queue"))
        box.fill("three")
        box.press("Enter")
        expect(queue).to_have_text(["three"])
        inside("touch /tmp/queue-on")
        expect(view.locator("#main .asked .text")).to_have_text("three")        # the agent had answered, so it is a new turn
        expect(queue).to_have_count(0)
        browser.close()
    check("the agent reads only what is left", [m["content"] for m in finish("queue")["messages"]] == ["Queue up", "read", "three", "read"], chat("queue"))
    check("and what it has read cannot be taken back", all(web("/apps/Chat/api/chats/queue/back", {"time": t})[0] == 500 for t in (late, chat("queue")["messages"][2]["time"])))


def test_can():
    """What a model can do is beside its name, without what its provider does not know."""
    inside("""mkdir -p /home/agent/providers; cat > /home/agent/providers/cans <<'EOF'
#!/bin/sh
[ "$1" = --list ] && printf 'sees\\nblind\\nunknown\\n' && exit
[ "$1 $2" = "--about sees" ] && echo '{"limit": 262144, "sees": true}' && exit
[ "$1 $2" = "--about blind" ] && { [ -e /tmp/can-loaded ] && echo '{"limit": 1048576, "sees": false}' || echo '{"limit": 0, "sees": false}'; exit; }
[ "$1" = --about ] && exit 1
cat > /dev/null; touch /tmp/can-loaded
echo '{"message": {"role": "assistant", "content": "read"}}'
EOF
chmod +x /home/agent/providers/cans
echo '{"provider": "cans", "model": "sees"}' > /home/agent/apps/Chat/data/chats/can.json""")
    web("/apps/Chat/api/chats/can", {"role": "user", "content": "What can you do"})
    finish("can")
    inside("rm /tmp/can-loaded")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"http://localhost:{PORT}/")
        view = page.frame_locator("iframe[src*='Chat/views/chat']")
        page.frame_locator("iframe[src*='Chat/views/history']").get_by_text("What can you do").first.click()
        can = view.locator("#main .can")
        expect(can.get_by_role("img", name="Sees pictures")).to_be_visible()
        expect(can).to_have_text("262K")
        def pick(model):
            web("/apps/Chat/api/chats/can/about", {"provider": "cans", "model": model})
        pick("blind")
        expect(can.get_by_role("img", name="Does not see pictures")).to_be_visible()
        expect(can).to_have_text("")
        web("/apps/Chat/api/chats/can", {"role": "user", "content": "And now"})
        expect(can).to_have_text("1M")
        check("what the model of the chat can do is beside its name, also what is only known after it answered", True)
        pick("unknown")
        expect(can).to_be_hidden()
        check("nothing is there if its provider does not say", True)
        browser.close()
    web("/apps/Chat/api/chats/nothing-yet/about", {"provider": "ollama", "model": "fake"})
    inside("rm /home/agent/providers/cans")


def test_senders():
    """What did not come from the user says who sent it, and where the agent made room there is its summary."""
    from_app = {"role": "system", "from": {"app": "Garden"}}
    inside("mkdir -p /home/agent/apps/Garden/views; echo '<title>Garden</title>' > /home/agent/apps/Garden/views/main.html")
    web("/apps/Chat/api/chats/dry", {**from_app, "content": "Water the basil today"})
    finish("dry")
    web("/apps/Chat/api/chats/dry", {**from_app, "content": "The basil has water", "for": "user"})
    until(lambda: len(chat("dry")["messages"]) == 3)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"http://localhost:{PORT}/")
        view = page.frame_locator("iframe[src*='Chat/views/chat']")
        page.frame_locator("iframe[src*='Chat/views/history']").get_by_text("Water the basil").first.click()
        asked, did, box = view.locator("#main .asked"), view.locator("#main .did"), view.get_by_label("Message", exact=True)
        expect(asked).to_have_text("GardenappThe basil has water")
        expect(did).to_have_text("")
        expect(view.locator("#main .answer")).to_have_text("")
        box.press("Alt+ArrowUp")
        expect(asked).to_have_text("GardenappWater the basil today")
        expect(view.locator("#main .answer")).to_contain_text("done")
        inside("echo 'They talked about basil.' | /core/built-in/apps/Chat/plugins/nearly-full/make-room /home/agent/apps/Chat/data/chats/dry.jsonl")
        box.fill("SAY And the mint?")
        box.press("Enter")
        expect(asked).to_have_text("SAY And the mint?")
        expect(did.locator(".room")).to_have_count(0)
        box.press("Alt+ArrowUp")
        box.press("Alt+ArrowUp")
        expect(asked).to_have_text("GardenappWater the basil today")
        did.locator(".room summary").click()
        expect(did.locator(".room")).to_have_text("The agent has only a summary of thisThey talked about basil.")
        view.get_by_role("button", name="See them all").click()
        expect(view.locator("#main .row .from")).to_have_text(["Garden", "Garden"])
        browser.close()
    inside("rm -r /home/agent/apps/Garden")


def test_quote():
    """Words that the user selects in an answer go with their next message."""
    web("/apps/Chat/api/chats/quote", {"role": "user", "content": "SAY Soup keeps three days"})
    time = finish("quote")["messages"][-1]["time"]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"http://localhost:{PORT}/")
        view = page.frame_locator("iframe[src*='Chat/views/chat']")
        page.frame_locator("iframe[src*='Chat/views/history']").get_by_text("SAY Soup keeps").first.click()
        view.locator("#main .answer .assistant p").first.evaluate("p => { const r = new Range(); r.setStart(p.firstChild, 0); r.setEnd(p.firstChild, 10); getSelection().removeAllRanges(); getSelection().addRange(r); }")
        expect(view.get_by_role("button", name="Ask on the side")).to_be_visible()
        view.get_by_role("button", name="Quote", exact=True).click()
        expect(view.locator("#main .quoted")).to_have_text("Soup keeps")
        box = view.get_by_label("Message", exact=True)
        box.fill("Why?")
        box.press("Enter")
        expect(view.locator("#main .asked .text")).to_have_text("Why?")
        expect(view.locator("#main .asked .quote")).to_have_text("Soup keeps")
        expect(view.locator("#main .quoted")).to_be_empty()
        until(lambda: len(chat("quote")["messages"]) == 4)
        view.locator("#main .asked .quote").click()
        expect(view.locator("#main .asked .text")).to_have_text("SAY Soup keeps three days")
        browser.close()
    asked = finish("quote")["messages"][2]
    check("the message has only what the user wrote, and the quote beside it", asked["content"] == "Why?" and asked["attached"] == [{"quote": "Soup keeps", "time": time, "said": True}], asked)
    sent = [m["content"] for m in requests("quote")[-1][-2:]]
    check("the model is told that it is a quote, and from where", sent == ["<system-message>\nIn the next message, the user quotes this, from your answer to “SAY Soup keeps three days”:\n> Soup keeps\n</system-message>", "Why?"], sent)


def test_blank():
    """Views that would stay blank, because what they give to novum.follow has a mistake."""
    def view(name, script):
        inside(f"mkdir -p /home/agent/apps/Blank/views; echo '<!doctype html><script src=\"/novum.js\"></script><script>{script}</script>' > /home/agent/apps/Blank/views/{name}.html")
        page = browser.new_page()
        page.goto(f"http://localhost:{VIEWS}/apps/Blank/views/{name}.html")

    def said(name):
        return problems().get(f"apps/Blank/{name} in the browser", "")

    with sync_playwright() as p:
        browser = p.chromium.launch()
        view("reads", "novum.follow(async () => (await novum.load(\"x.json\")).items, use => {})")
        view("shows", "novum.follow(async () => 1, now => now.items.length)")
        check("a view that fails to show what it read is reported", until(lambda: "length" in said("shows"), 4), problems())
        check("one that cannot read is too, but not at once", said("reads") == "" and until(lambda: "items" in said("reads"), 10), problems())
        inside("mkdir -p /home/agent/apps/Blank/data; echo '{\"items\": []}' > /home/agent/apps/Blank/data/x.json")
        check("and no more when it can", until(lambda: not said("reads"), 5) and said("shows"), problems())
    inside("rm -r /home/agent/apps/Blank")


def test_off():
    """What the page says while novum is off. Its clock is moved on, so that nobody has to wait."""
    with sync_playwright() as p:
        page = p.chromium.launch().new_page()
        page.clock.install()
        page.goto(f"http://localhost:{PORT}/")
        ask = page.frame_locator("iframe[src*='Chat/views/chat']").get_by_label("Message", exact=True)
        ask.fill("keep this")
        box, bar = page.locator("#repair"), page.locator("#status")
        subprocess.run(["docker", "stop", "-t", "0", NAME], check=True, capture_output=True)
        ask.press("Enter")
        page.wait_for_timeout(1500)
        expect(ask).to_have_value("keep this")
        check("when novum stops, the page says nothing at first, and what was not sent is still there", box.is_hidden() and bar.inner_text() == "", (box.inner_text(), bar.inner_text()))
        page.clock.fast_forward(10_000)
        expect(box).to_contain_text("Reconnecting")
        page.clock.fast_forward(50_000)
        expect(box).to_contain_text("Not connected")
        subprocess.run(["docker", "start", NAME], check=True, capture_output=True)
        expect(box).to_be_hidden(timeout=30_000)
        check("it says when novum stays off, until it is back", ask.input_value() == "keep this" and bar.inner_text() == "", bar.inner_text())
