added: The command log, for everything that is logged or wrong

`log TEXT` writes a line in the log of your app. `log --problem TEXT` also puts it on the list of what is wrong now and prints an id, and `log --fixed ID` takes it off. See /core/help/apps.md. Use it in your apps and tools instead of a way of your own.

- Every line in a log has the time, also what an app or an install only prints.
- A log goes on when its app or install starts again, with a line `[starting]` for each time. It was emptied before.
- /run/novum/problems.json is a list now, of `{"id", "in", "problem"}`. It was an object. Change what of yours reads it.
- A Chat of your own from before this cannot read that list. Take over how the built-in Chat does it, in `chat/problems` and wherever that is used, or delete yours if it has nothing you want to keep.
