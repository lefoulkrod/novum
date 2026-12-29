# Rules for novum

Run `./dev check` after every change, and `./dev test` before you open a pull request. Both need only Docker. `check.py` has the detailed code rules, and says what to do when one is broken.

## Tests

Test at public API boundaries: HTTP, commands, files, or what a package exports. Do not write classic unit tests that mock the internals of things. If something outside has to be replaced, such as a model service, run a fake one.

## Code

- This is a work in progress. Do not keep code for backwards compatibility. Change things and delete the old way.
- Keep the core small. If the agent can build it, leave it out. What the agent may change goes in `core/originals`.
- The agent is smart. Tell it clearly how things are before you add a rule or a protection.
- The core knows nothing about chats, and Chat knows nothing about a service that has models.
- The recovery button and `/?recovery` use only what is in `core/index.html`, so that they work when the rest of the page is broken.
- No key may leave the proxy: not to the agent, a log or an error message.
