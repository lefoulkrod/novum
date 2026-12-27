# Rules for novum

`uv run check.py` checks the rules marked with ✓. It runs ruff, mypy and import-linter, and then its own checks for what they cannot see. Run it after every change. `python3 test.py` runs it too.

## Packages

Each folder in `core/novum` is a package.

- ✓ `__init__.py` lists what a package exports. It exports only what other code uses.
- ✓ Other code imports only that, never a package's files or its private names. Both start with `_`.
- ✓ A package is given what it depends on: other packages' objects, folders, addresses and settings. Only `core.py` creates and connects them.
- ✓ Nothing that can change is kept outside an object.
- ✓ Packages do not import each other in a circle.

## Tests

- Unit tests are not needed. `test.py` tests the real core in a container, with a fake model server.
- ✓ If there is a unit test, it uses only a package's public API.
- ✓ No mocks of internals. Pass a fake in instead.

## The harness

- Keep the core small. If the agent can build it, leave it out.
- ✓ The core's own views use only `novum.js`, the same functions the agent has.
