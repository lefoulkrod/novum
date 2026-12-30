"""Tests the setup screen in a real browser, in a novum that has no model yet."""
import json
import re

from harness import PORT, VIEWS, chat, check, finish, inside, until, web
from playwright.sync_api import Page, expect, sync_playwright

NAMES = ["Anthropic", "DeepSeek", "Google", "Groq", "Mistral", "Ollama", "OpenAI", "OpenRouter", "xAI", "Other"]


def picked():
    return json.loads(inside("cat /home/agent/model.json"))


def test_setup():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            expect.set_options(timeout=15000)
            for part in (first_model, in_chat, a_part_fails, another_one, an_address, in_recovery):
                page = browser.new_context().new_page()
                page.set_default_timeout(15000)
                wrong: list[str] = []
                listen(page, wrong)
                try:
                    part(page)
                    check(f"{part.__name__}: the page has no errors of its own", not wrong or part is a_part_fails, wrong)
                except Exception as e:      # the next part can still say something
                    check(part.__name__, False, f"{e}\n{page.locator('body').inner_text()}\n{wrong}")
        finally:
            browser.close()


def listen(page: Page, wrong):
    page.on("pageerror", lambda e: wrong.append(str(e)))


def at(page: Page, title):
    expect(page.locator("#setup h1")).to_have_text(title)


def add_key(page: Page, button, secret, shown):
    with page.expect_popup() as opened:
        page.get_by_role("button", name=button).click()
    window = opened.value
    expect(window.locator("#only b")).to_be_visible()
    check("the Secrets window has the name and says where the key goes, and asks only for the key",
          shown[0] == window.locator("#one h1").inner_text() and shown[1] == window.locator("#only b").inner_text() and window.locator("input:visible, textarea:visible").count() == 1, window.locator("body").inner_text())
    expect(page.get_by_text("Waiting for the key")).to_be_visible()
    window.locator("#secret").fill(secret)
    window.get_by_role("button", name="Save").click()
    check("and closes itself when it is saved", until(lambda: page.evaluate("1") and window.is_closed(), 5))


def first_model(page: Page):
    page.goto(f"http://localhost:{VIEWS}/apps/Chat/views/chat.html")
    page.evaluate("sessionStorage.draft = 'left over'")         # the browser keeps what another novum had at this address
    page.goto(f"http://localhost:{PORT}/novum.css")
    page.evaluate("""sessionStorage.shared = '{"Chat/open": "gone"}'""")
    page.goto(f"http://localhost:{PORT}/")
    at(page, "Welcome to Novum")
    expect(page.locator(".providers button")).to_have_count(len(NAMES))
    names = page.locator(".providers b").all_inner_texts()
    check("a new novum asks first where the models come from", names == NAMES, names)
    check("none is ready, and it cannot be closed", not page.get_by_text("Ready").count() and not page.get_by_role("button", name="Close", exact=True).count())
    check("the recovery button is still there", page.evaluate("document.elementFromPoint(innerWidth - 50, 24).closest('button')?.id") == "rescue")
    page.keyboard.press("Control+k")
    check("and nothing else opens over it", not page.locator("#command-center").is_visible())

    page.get_by_role("button", name="OpenAI GPT").click()
    at(page, "Connect OpenAI")
    check("it says where to get a key", page.locator("#setup .link").get_attribute("href") == "https://platform.openai.com/api-keys")
    add_key(page, "Add key", "real-setup", ("Add openai", "127.0.0.1:9997"))
    at(page, "Pick a model from OpenAI")
    expect(page.locator(".list .name")).to_have_count(2)
    check("it goes on by itself, to the models that the provider lists", page.locator(".list .name").all_inner_texts() == ["gpt-9", "gpt-8"] and page.get_by_placeholder("Search 2 models").count() == 1, page.locator(".list").inner_text())
    page.get_by_label("Search models").fill("8")
    expect(page.locator(".list .name")).to_have_text(["gpt-8"])
    page.locator(".list button").click()
    page.get_by_role("button", name="Start").click()
    expect(page.locator("#setup .wrong")).to_contain_text("no credit left at OpenAI")
    check("a test that fails says why, and picks nothing", "You exceeded your current quota" in page.locator("#setup .wrong").inner_text() and web("/api/views")[1].count('"setup": true') == 1 and page.get_by_role("button", name="Try again").is_enabled())
    page.get_by_label("Search models").fill("")
    page.locator(".list button", has_text="gpt-9").click()
    page.get_by_role("button", name="Start").click()
    at(page, "Pick a look")
    expect(page.locator(".looks b")).to_have_text(["Slate", "Forest", "Indigo", "Plum"])
    color = "getComputedStyle(document.body).getPropertyValue('--color-accent')"
    first = page.evaluate(color)
    page.locator(".looks label", has_text="Forest").click()
    page.wait_for_function(f"{color} !== {json.dumps(first)}")
    page.get_by_role("button", name="Done").click()
    page.wait_for_function("document.querySelector('#setup').hidden")
    view = next(f for f in page.frames if "/views/chat" in f.url)
    check("the look that was picked is in the page and in the views", view.evaluate(color) == page.evaluate(color) != first, view.evaluate(color))
    def shown():
        return view.evaluate("[document.querySelector('.model').innerText, document.querySelector('textarea').value]")
    until(lambda: shown() == ["gpt-9", ""], 0.5)      # the view was told to look. By itself, it does so each second
    said = shown()
    check("Chat has that model at once, and an empty box", said == ["gpt-9", ""] and page.evaluate("!sessionStorage.shared"), said)
    check("one that works is picked", picked() == {"provider": "openai", "model": "gpt-9"}, picked())
    web("/apps/Chat/api/chats/after", {"text": "hello"})
    check("and Chat uses it", finish("after")["messages"][-1]["content"] == "openai is done", chat("after"))
    owner = inside("stat -c %U /home/agent/model.json").strip()
    check("the file is the agent's", owner == "agent", owner)


def in_chat(page: Page):
    page.goto(f"http://localhost:{PORT}/")
    view = page.frame_locator('iframe[src*="/apps/Chat/views/chat"]')
    view.get_by_role("button", name="gpt-9").click()
    expect(view.locator(".picker .all button")).to_have_text(["gpt-9", "gpt-8"])
    check("Chat has only the models of what is connected", view.locator(".picker .tool").all_inner_texts() == ["OpenAI"], view.locator(".picker").inner_text())
    view.locator(".picker .all button", has_text="gpt-8").click()
    view.locator("textarea").first.fill("hello")
    page.keyboard.press("Enter")
    expect(view.locator(".error")).to_contain_text("no credit left at OpenAI")
    view.locator(".error").get_by_role("button", name="Model providers").click()
    at(page, "Model providers")
    page.keyboard.press("Escape")
    view.get_by_role("button", name="gpt-8").click()
    view.locator(".picker .all button").nth(1).wait_for()
    view.locator(".picker").get_by_role("button", name="Model providers").click()
    at(page, "Model providers")
    web("/apps/Chat/api/model", {"provider": "openai", "model": "gpt-9"})
    check("and opens the setup, from there and from an error", True)


def a_part_fails(page: Page):
    """A browser stops what it loads when a container starts, because the network changes."""
    for file in ("/windows/draw.js", "/windows/setup.css", "/novum.js", "/chats.js"):
        page.route(f"**{file}", lambda route: route.abort("failed"), times=1)
    page.goto(f"http://localhost:{PORT}/")
    view = page.frame_locator('iframe[src*="/apps/Chat/views/chat"]')
    expect(view.get_by_role("button", name="gpt-9")).to_be_visible()
    expect(page.locator("#status")).to_be_empty()
    check("a page of which a part did not load loads again by itself", "in the browser" not in inside("cat /run/novum/problems.json"), inside("cat /run/novum/problems.json"))


def another_one(page: Page):
    page.goto(f"http://localhost:{PORT}/")
    page.locator("#find").click()
    page.locator("#ask").fill("provider")
    page.keyboard.press("Enter")
    at(page, "Model providers")
    expect(page.locator(".providers button", has_text="Ready")).to_have_text(["OpenAIGPTReady"])
    page.get_by_role("button", name="OpenAI GPT").click()
    at(page, "Pick a model from OpenAI")
    page.get_by_role("button", name="Replace key").click()
    at(page, "Connect OpenAI")
    add_key(page, "Open again", "real-setup-2", ("Replace openai", "127.0.0.1:9997"))
    at(page, "Pick a model from OpenAI")
    page.keyboard.press("Escape")
    at(page, "Model providers")
    page.keyboard.press("Escape")
    expect(page.locator("#setup")).to_be_hidden()
    check("it can be opened again, to change a key, and closed", picked()["model"] == "gpt-9")


def an_address(page: Page):
    page.goto(f"http://localhost:{PORT}/")
    inside("rm /home/agent/model.json")
    at(page, "Welcome to Novum")
    page.get_by_role("button", name="Ollama").click()
    at(page, "Connect Ollama")
    field = page.get_by_label("Address")
    check("Ollama has the usual address filled in", field.input_value() == "http://host.docker.internal:11434", field.input_value())
    field.fill("http://127.0.0.1:9")
    page.get_by_role("button", name="Connect").click()
    expect(page.locator("#setup .wrong")).to_contain_text("Nothing answers at this address.")
    check("a key is only offered for an address that can take one", not page.get_by_role("button", name="Add a key").count())
    field.fill("https://models.example")
    expect(page.get_by_role("button", name="Add a key, if it needs one")).to_be_visible()
    add_key(page, "Add a key", "real-setup-3", ("Add ollama", "models.example"))
    expect(page.get_by_text("Key saved")).to_be_visible()
    field.fill("http://127.0.0.1:9999")
    field.press("Enter")
    at(page, "Pick a model from Ollama")
    page.locator(".list button", has_text="fake").click()
    page.get_by_role("button", name="Start").click()
    expect(page.locator("#setup")).to_be_hidden()
    check("an address that works is kept", picked() == {"provider": "ollama", "model": "fake"} and json.loads(inside("cat /home/agent/addresses.json")) == {"ollama": "http://127.0.0.1:9999"}, inside("cat /home/agent/addresses.json"))


def in_recovery(page: Page):
    inside("""printf '#!/bin/sh\\necho x\\n' > /home/agent/providers/mine; chmod +x /home/agent/providers/mine; echo '{"provider": "mine", "model": "x"}' > /home/agent/model.json""")
    page.goto(f"http://localhost:{PORT}/")
    check("a provider of the agent's counts", until(lambda: '"setup": false' in web("/api/views")[1]))
    web("/api/recovery", {"on": True})
    at(page, "Welcome to Novum")
    check("in recovery mode it does not, so setup asks for another one, and can be closed", until(lambda: page.get_by_role("button", name="Close", exact=True).count(), 10))
    page.get_by_role("button", name="Close", exact=True).click()
    expect(page.locator("#setup")).to_be_hidden()
    web("/api/recovery", {"on": False})
    check("and after it, all is as before", until(lambda: '"setup": false' in web("/api/views")[1], 30) and re.sub(r"\s", "", inside("cat /home/agent/model.json")) == '{"provider":"mine","model":"x"}')
