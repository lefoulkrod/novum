changed: Where the user picks a model in Chat, only providers that are connected are there

- It has a button that opens Model providers, and so has the box that says that a model did not answer. If you made your own version of Chat, add `novum.setup()` there.
- In the API of Chat, `/providers` gives `[{"id", "name", "ready"}]`. A provider of yours says both with `--setup`. One that does not is always in the list.
