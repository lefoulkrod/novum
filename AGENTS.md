# Rules for novum

Run `./dev check` after every change. `./dev test` runs it too. Both need only Docker.

## Tests

Test at public API boundaries: HTTP, commands, files, or what a package exports. Do not write classic unit tests that mock the internals of things. If something outside has to be replaced, such as a model service, run a fake one.

## Code

- Keep the core small. If the agent can build it, leave it out. What the agent may change goes in `core/originals`.
- The agent is smart. Tell it clearly how things are before you add a rule or a protection.
- The core runs as root, and the agent's programs as `agent`. What the core makes in the agent's home it gives to the agent, with `hand_over` or `make_folder` of `novum.files`.
- The core knows nothing about chats, and Chat knows nothing about a service that has models.
- The recovery button and `/?recovery` use only what is in `core/index.html`, so that they work when the rest of the page is broken.
- No key may leave the proxy: not to the agent, a log or an error message.
