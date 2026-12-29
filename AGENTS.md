# Rules for novum

`./dev check` checks the rules marked with ✓. It runs ruff, mypy, import-linter and Go's own tools, and then its own checks for what they cannot see. Run it after every change. `./dev test` runs it too. Everything runs in containers, so nothing but Docker has to be installed.

## Packages

Each folder in `core/novum` is a package of the core. Each folder in `core/originals/apps/Chat/chat` is a package of Chat. The two share no code, because the agent runs and edits a copy of Chat.

- ✓ `__init__.py` lists what a package exports. It exports only what other code uses.
- ✓ Other code imports only that, never a package's files or its private names. Both start with `_`.
- ✓ A package is given what it depends on: other packages' objects, folders, addresses and settings. Only `core.py`, and the tool `original`, creates and connects those of the core, and `main.py` those of Chat.
- ✓ Nothing that can change is kept outside an object.
- ✓ Packages do not import each other in a circle.

## Tests

- Unit tests are not needed. `test.py` tests the real core in a container, with a fake Ollama and a fake Claude.
- ✓ If there is a unit test, it uses only a package's public API.
- ✓ No mocks of internals. Pass a fake in instead.

## The harness

- Keep the core small. If the agent can build it, leave it out.
- The agent is smart. Tell it clearly how things are before you add a rule or a protection.
- Chat knows nothing about a service that has models. What is about one is in its model tool, and `core/help/models.md` is the contract between them.
- Only what must hold when all else breaks is in the core. The rest is in `core/originals`, and the agent gets a copy to change.
- The core knows nothing about chats. What is about them is in the Chat app.
- ✓ The views of Chat use only `novum.js`, the same functions the agent has.
- The page is `core/index.html` with the files in `core/page`, which the browser loads as they are. What the recovery button and `/?recovery` need is in `index.html` itself and uses none of the others, so that it works when one of those is broken.
- Help pages in `core/help` are only for the core. An app explains itself in its code.

## The proxy

- It holds the keys. No key may reach the agent, a log or an error message.
- Its packages are in `proxy/internal`. `main.go` creates and connects them, as `core.py` does.
