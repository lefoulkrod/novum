# Rules for novum

Run `./dev check` after every change, and `./dev test` before you merge. Both need only Docker.

- Ask the user before you add something that goes beyond what README.md says novum is.
- Test from the outside: HTTP, commands, files, or what a package exports. No unit tests, and no mocks of internals. Pass in what a test has to control, and run a fake service in place of a real one.
- Keep the tests fast.
- Let a linter enforce a rule where one can. Ask the user before you write a check of our own.
- No secret leaves the secrets container, not even in a log or an error. Read secrets/README.md before you change anything there.

## Pull requests

- The title is a [Conventional Commit](https://www.conventionalcommits.org), such as `fix(secrets): keep the spaces in a password`. Squash when you merge, so that it becomes the commit.
- A `feat`, `fix` or `perf`, or any with a `!`, adds a file to `core/changes`, such as `2026-12-30-spaces-in-passwords.md`. Its first line is `added`, `changed`, `fixed` or `removed`, a colon, and what it is. The agent reads it when the user asks for updates, so say what is different for the agent and what it has to do.
