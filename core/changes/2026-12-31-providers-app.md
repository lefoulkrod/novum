changed: Model providers is an app that you can change, and a provider keeps its token and its address in a config file of its own

- `NAME --connect` reads `{"token": "...", "address": "..."}` from its input, checks it and keeps it. Those that come with novum have it in /home/agent/providers, such as openai.json. A provider does not run `secrets` or read /home/agent/addresses.json any more. After it is connected, you just run it.
- In `--setup`, `key` is now `secret`, with `host`, `header` and `page`. Its `name` and `saved` are gone, and so is `--setup ADDRESS`. `ready` stays. If you have a provider with these, change it, or the user cannot connect it in Model providers. /core/help/providers.md has all of it.
- Exit code 4 of a provider means that it is not connected or that its token is not accepted. Chat then shows a Connect button. Code 3 is also for an `effort` that the model does not know.
- Model providers is in /core/built-in/apps/Providers. A new novum shows it because Chat asks for it. `novum.setup()` is gone: use `novum.show("Providers/main")`. If you have your own version of Chat, change it in views/chat/picker.js and views/chat/pane.js.
- A view can also call `novum.show(view, { fill: true })` for the whole page, `novum.close()`, `novum.looks()` and `novum.secrets()`, which opens the Secrets window for one secret. /core/ui/novum.js says how.
- The addresses under /api/providers are gone. Run the provider instead.
- $ANTHROPIC_API_KEY, $OPENAI_BASE_URL and the like, $OLLAMA_URL and /home/agent/keys/anthropic are not used any more. Give the provider what it needs with `--connect`.
