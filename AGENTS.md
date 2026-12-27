# Rules for novum

## Tests

- Do not mock internals. A test never replaces a function, class or module inside the code it tests.
- Unit tests are optional. If there are any, they test a package from outside, through its public API.
- To stand in for something outside the package, such as the model server, pass a fake one in through the public API.
- `test.py` runs the real core in a throwaway container. Only the model server is fake.

## Packages

- Every package has a small public API. Other code uses only that.
- A package is given what it depends on, such as the model's address, a folder or a clock. It does not look them up itself.
- If something is hard to test without mocking internals, change the package's API.

## The harness

- Keep the core small. If the agent can build it, leave it out of the core.
- The core's own views use only `novum.js`, the same functions the agent has.
