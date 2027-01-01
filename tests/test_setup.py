"""Tests Model providers in a real browser, in a novum that has no model yet."""
import json

from harness import PORT, VIEWS, chat, check, finish, inside, until, web
from playwright.sync_api import FrameLocator, Page, Route, expect, sync_playwright

NAMES = ["Anthropic", "DeepSeek", "Google", "Groq", "Mistral", "Ollama", "OpenAI", "OpenRouter", "xAI", "Other"]


def picked():
    return json.loads(inside("cat /home/agent/model.json"))


def test_setup():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            expect.set_options(timeout=15000)
            for part in (first_model, in_chat, a_part_fails, another_one, an_address):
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
    """The view, when it is at a screen with this title."""
    view = page.frame_locator('iframe[src*="/apps/Providers/views/main"]')
    expect(view.locator("h1")).to_have_text(title)
    return view


def open_secrets(page: Page, view: FrameLocator, button):
    with page.expect_popup() as opened:
        view.get_by_role("button", name=button).click()
    return opened.value


def add_key(page: Page, view: FrameLocator, window: Page, secret, shown):
    expect(window.locator("#only b")).to_be_visible()
    check("the Secrets window has the name and says where the key goes, and asks only for the key",
          shown[0] == window.locator("#one h1").inner_text() and shown[1] == window.locator("#only b").inner_text() and window.locator("input:visible, textarea:visible").count() == 1, window.locator("body").inner_text())
    expect(view.get_by_text("Waiting for the key")).to_be_visible()
    window.locator("#secret").fill(secret)
    window.get_by_role("button", name="Save").click()
    check("and closes itself when it is saved", until(lambda: page.evaluate("1") and window.is_closed(), 5))


def first_model(page: Page):
    page.goto(f"http://localhost:{VIEWS}/apps/Chat/views/chat.html")
    page.evaluate("sessionStorage.draft = 'left over'")         # the browser keeps what another novum had at this address
    page.goto(f"http://localhost:{PORT}/novum.css")
    page.evaluate("""sessionStorage.links = '{"Chat/chat": "#gone"}'""")
    page.goto(f"http://localhost:{PORT}/")
    view = at(page, "Welcome to Novum")
    expect(view.locator(".providers button")).to_have_count(len(NAMES))
    names = view.locator(".providers b").all_inner_texts()
    check("a new novum asks first where the models come from", names == NAMES, names)
    check("none is ready, and it is the first screen", not view.get_by_text("Ready").count() and not view.get_by_role("button", name="Back").count())
    check("and that is all there is on the page", page.locator("#stage iframe:visible").count() == 1 and "Providers" in (page.locator("#stage iframe:visible").get_attribute("src") or ""), page.locator("#stage").inner_html())

    view.get_by_role("button", name="OpenAI GPT").click()
    at(page, "Connect OpenAI")
    check("it says where to get a key", view.locator(".link").get_attribute("href") == "https://platform.openai.com/api-keys")
    add_key(page, view, open_secrets(page, view, "Add key"), "real-setup", ("Add openai", "127.0.0.1:9997"))
    at(page, "Pick a model from OpenAI")
    expect(view.locator(".list .name")).to_have_count(2)
    check("it goes on by itself, to the models that the provider lists", view.locator(".list .name").all_inner_texts() == ["gpt-9", "gpt-8"] and view.get_by_placeholder("Search 2 models").count() == 1, view.locator(".list").inner_text())
    view.get_by_label("Search models").fill("8")
    expect(view.locator(".list .name")).to_have_text(["gpt-8"])
    view.locator(".list button").click()
    view.get_by_role("button", name="Start").click()
    expect(view.locator(".wrong")).to_contain_text("no credit left at OpenAI")
    check("a test that fails says why, and picks nothing", "You exceeded your current quota" in view.locator(".wrong").inner_text() and "No such file" in inside("cat /home/agent/model.json") and view.get_by_role("button", name="Try again").is_enabled())
    view.get_by_label("Search models").fill("")
    view.locator(".list button", has_text="gpt-9").click()
    view.get_by_role("button", name="Start").click()
    expect(page.locator("#looks h1")).to_have_text("Pick a look")
    expect(page.locator(".looks b")).to_have_text(["Slate", "Forest", "Indigo", "Plum"])
    color = "getComputedStyle(document.body).getPropertyValue('--color-accent')"
    first = page.evaluate(color)
    page.locator(".looks label", has_text="Forest").click()
    page.wait_for_function(f"{color} !== {json.dumps(first)}")
    page.get_by_role("button", name="Done").click()
    page.wait_for_function("document.querySelector('#looks').hidden")
    view = next(f for f in page.frames if "/views/chat" in f.url)
    check("the look that was picked is in the page and in the views", view.evaluate(color) == page.evaluate(color) != first, view.evaluate(color))
    def shown():
        return view.evaluate("[document.querySelector('.model').innerText, document.querySelector('textarea').value]")
    until(lambda: shown() == ["gpt-9", ""], 0.5)      # the view was told to look. By itself, it does so each second
    said = shown()
    check("Chat has that model at once, and an empty box", said == ["gpt-9", ""] and "gone" not in page.evaluate("sessionStorage.links ?? ''"), said)
    expect(page.locator('#stage iframe[src*="/apps/Providers/"]:visible')).to_have_count(0)
    check("and Model providers is closed", "Providers/main" in json.loads(inside("cat /home/agent/layout.json"))["closed"], inside("cat /home/agent/layout.json"))
    check("one that works is picked", picked() == {"provider": "openai", "model": "gpt-9"}, picked())
    web("/apps/Chat/api/chats/after", {"role": "user", "content": "hello"})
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
    view.get_by_role("button", name="gpt-8").click()
    view.locator(".picker .all button").nth(1).wait_for()
    view.locator(".picker").get_by_role("button", name="Model providers").click()
    at(page, "Model providers")
    web("/apps/Chat/api/chats/nothing-yet/about", {"provider": "openai", "model": "gpt-9"})
    check("and opens Model providers, from there and from an error", True)


def a_part_fails(page: Page):
    """A browser stops what it loads when a container starts, because the network changes."""
    for file in ("/windows/draw.js", "/windows/looks.css", "/novum.js", "/chats.js"):
        page.route(f"**{file}", lambda route: route.abort("failed"), times=1)
    lost: list[str] = []            # by one view, which is whole the fourth time. The view also asks for the file itself, to see if it is there again
    def lose(route: Route):
        if route.request.resource_type != "script" or len(lost) == 3:
            return route.continue_()
        lost.append(route.request.url)
        route.abort("failed")
    page.route("**/chat/chat.js", lose)
    page.goto(f"http://localhost:{PORT}/")
    view = page.frame_locator('iframe[src*="/apps/Chat/views/chat"]')
    expect(view.get_by_role("button", name="gpt-9")).to_be_visible()
    expect(page.locator("#status")).to_be_empty()
    check("a page of which a part did not load loads again by itself", "in the browser" not in inside("cat /run/novum/problems.json"), inside("cat /run/novum/problems.json"))


def another_one(page: Page):
    page.goto(f"http://localhost:{PORT}/")
    expect(page.locator("#stage iframe").first).to_be_visible()       # before that, the button does nothing
    page.locator("#find").click()
    page.locator("#ask").fill("provider")
    page.keyboard.press("Enter")
    view = at(page, "Model providers")
    expect(view.locator(".providers button", has_text="Ready")).to_have_text(["OpenAIGPTReady"])
    view.get_by_role("button", name="OpenAI GPT").click()
    at(page, "Pick a model from OpenAI")
    first = open_secrets(page, view, "Replace key")
    at(page, "Connect OpenAI")
    open_secrets(page, view, "Open again")
    add_key(page, view, first, "real-setup-2", ("Replace openai", "127.0.0.1:9997"))
    at(page, "Pick a model from OpenAI")
    expect(view.locator(".list button")).to_have_count(2)
    view.locator("input").press("Escape")
    at(page, "Model providers")
    check("it can be opened again, to change a key", picked()["model"] == "gpt-9")


def an_address(page: Page):
    page.goto(f"http://localhost:{PORT}/")
    inside("rm /home/agent/model.json")
    view = at(page, "Welcome to Novum")
    view.get_by_role("button", name="Ollama").click()
    at(page, "Connect Ollama")
    field = view.get_by_label("Address")
    check("Ollama has the usual address filled in", field.input_value() == "http://host.docker.internal:11434", field.input_value())
    field.fill("http://127.0.0.1:9")
    view.get_by_role("button", name="Connect").click()
    expect(view.locator(".wrong")).to_contain_text("Ollama does not answer.")
    check("a key is only offered for an address that can take one", not view.get_by_role("button", name="Add a key").count())
    field.fill("https://models.example")
    expect(view.get_by_role("button", name="Add a key, if it needs one")).to_be_visible()
    add_key(page, view, open_secrets(page, view, "Add a key"), "real-setup-3", ("Add ollama", "models.example"))
    expect(view.get_by_text("Key saved")).to_be_visible()
    field.fill("http://127.0.0.1:9999")
    field.press("Enter")
    at(page, "Pick a model from Ollama")
    view.locator(".list button", has_text="fake").click()
    view.get_by_role("button", name="Start").click()
    page.locator("#looks").get_by_role("button", name="Done").click()
    expect(page.locator("#looks")).to_be_hidden()
    config = json.loads(inside("cat /home/agent/providers/ollama.json"))
    check("an address that works is kept, without the key for another one", picked() == {"provider": "ollama", "model": "fake"} and config == {"address": "http://127.0.0.1:9999"}, config)
