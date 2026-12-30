# Rules for novum

Run `./dev check` after every change. `./dev test` runs it too. Both need only Docker.

## Tests

Test at public API boundaries: HTTP, commands, files, or what a package exports. Do not write classic unit tests that mock the internals of things. If something outside has to be replaced, such as a model service, run a fake one.

`tests/test.py` runs all tests and has those of the core. `tests/harness.py` starts novum and talks to it, `tests/fakes.py` has the fake services, `tests/test_providers.py` tests the providers, `tests/test_setup.py` the setup screen in a browser, `tests/test_repair.py` repairs, and `tests/test_secrets.py` tests Secrets, also its window in a real browser. When you change Secrets, `./dev test secrets window` is enough until you are done. Call every real secret in a test `real-…`, so that `test_no_leak` finds it where it must not be.

## Changes

Every pull request adds a file to `core/changes`, such as `2026-12-29-rename-look.md`, and the check fails without one. The agent reads these when its user asks it to look for updates, so write it for the agent: what is different for it, and what it has to do. The first line is `added`, `changed`, `fixed`, `removed` or `internal`, a colon, and what it is in one line. `internal` is for what the agent would not notice, also not in its own version of Chat or a tool.

## Code

- Keep the core small. If the agent can build it, leave it out. What the agent may have its own version of goes in `core/built-in`.
- The agent is smart. Tell it clearly how things are before you add a rule or a protection.
- The core runs as root, and the agent's programs as `agent`. What the core makes in the agent's home it gives to the agent, with `make_folder` or `write_json` of `server.files`.
- The core knows nothing about chats, and neither it nor Chat knows anything about a service that has models. What setup shows of one comes from its provider, with `--setup`.
- `core/repair` repairs what is broken, also Chat. The agent cannot have its own version of it, and it uses nothing that the agent made but the providers of models. What the user sees of it is one box on the page. No view, and no bar, says what is broken.
- The user types a secret only in what the secrets container serves, which is in `secrets/internal/page`, or in its terminal commands. That page is never in a frame, because a view beside it can take the focus and with it the secret. The agent can call all that the browser can, so nothing there gives out a secret or changes where a saved one goes. A saved address, or one in the link that setup opens the page with, can be from the agent. So never fill it in where the user types a new secret without showing right there where the secret goes.
- No secret may leave the secrets container: not to the agent, a log or an error message.
