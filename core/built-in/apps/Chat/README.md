# Chat

An agent with a shell and eyes, its conversations, and two views: `chat` and `history`. It answers in them, and goes on when the user has closed them.

`main.py` reads the settings and connects the packages in `chat`. `chats.js` is what the views share: all they can ask of the API.

## Data

All of it is in /home/agent/apps/Chat/data, also when the built-in Chat runs.

| | |
|---|---|
| `chats/ID.jsonl` | A chat, with one message in JSON on each line |
| `chats/ID.json` | What is known about it: `provider` and `model`, `title` if the user gave it a name, and `unseen` if it finished and the user has not opened it since |
| `chats/ID.waiting` | Messages that the agent has not read yet, like those in the chat |
| `files/ID/` | What the user sent in it, and copies of pictures. They are deleted with the chat |
| `plugins/` | What you add to every chat. See below |
| `steps.jsonl` | What each answer of a model took |
| `background/` | A note of each command that runs in the background, and what the shell answers. It goes on when Chat starts again |

### A message

```json
{"role": "user", "for": "both", "content": "What about sage?", "time": 1798819573751}
```

It has the format in /core/help/providers.md, and more:

- `role`: `user` is only what the user wrote, and `assistant` and `tool` are the agent and its tools. All else is `system`.
- `from` says who sent a `system` message, and each has it: `{"app": "Garden"}`, `{"program": "check-backup"}` or `{"chat": "ID"}`. What Chat itself adds is from the app Chat. The model is told who sent it, in words.
- `for` says who gets it, and every message has it: `both`, `model` or `user`.
- `time` is when it was added, in milliseconds.
- `attached` is a list of what came with it, and `event` says what happened then, for the views.

What can be attached:

| | |
|---|---|
| `{"file": PATH}` | A file. The model is told its path |
| `{"picture": PATH, "small": PATH}` | A picture, which the model is shown. `small` is a smaller copy for the model, if there is one |
| `{"picture": PATH, "of": PATH}` | In an answer: a copy of a picture that it shows, and its path in the text |
| `{"quote": WORDS, "time", "said"}` | Words of this chat, the time of a message near them, and if the agent said them |
| `{"chat": ID, "asked", "questions", "known", "told"}` | What came out of a side chat. `told` is that in words, for the model |
| `{"command": PID, "status"}` | How a command in the background ended |

The events:

| | |
|---|---|
| `stopped` | The user pressed stop |
| `ended` | A command in the background ended |
| `room` | The agent made room, and this is its summary |
| `side` | Here the messages of a side chat begin |

You can edit a chat, also your own while you work in it. Keep every line, because a line that is gone is gone for the user too. One that is not JSON is left out, and is a problem that you are told of.

### Making room

A model takes only so much. This makes room in a chat that is nearly full or too long. The model then sees only what the user said, and your summary of the rest. The user still sees all of it.

```bash
/core/built-in/apps/Chat/plugins/nearly-full/make-room FILE <<'EOF'
SUMMARY
EOF
```

### A side chat

`ID_side_LETTERS.jsonl` is a question about another chat. Its first line is no message, but `{"side_of": "ID", "until": TIME, "words", "about"}`: it knows what that chat had until then, the words that it is about, and the time of a message near them.

## Views

`novum.show("Chat/chat#ID")` opens a chat, and `novum.show("Chat/chat#")` a new one. `Chat/chat#ID/TIME/WORDS` goes to the message that was written at that time and shows where the words are. Encode them with `encodeURIComponent`. With the ID of a side chat, that one is open beside its chat.

Each view can listen to these with `novum.listen`, or send them with `novum.notify`:

| | |
|---|---|
| `Chat/opened` | The ID of the chat that is open now, or an empty text for a new one. The view `chat` says it each time that it changes |
| `Chat/which` | Asks the view `chat` to say that again |
| `Chat/deleted` | The ID of a chat that was deleted |

## Plugins

A plugin is a folder in `data/plugins`, with any of these files:

| | |
|---|---|
| `prompt.md` | Text for the instructions, in every chat |
| `before` | A program that runs before each step. The model is shown what it prints, for that step. It can edit the chat |
| `after` | A program that runs after each step |

A step is one answer of the model, with the commands that it runs. The programs are executable, in any language, run in their own folder, and have 10 seconds. They get CHAT_ID, CHAT_FILE, TOKENS_USED, which is what the last step took, and TOKENS_LIMIT, the most that the model takes, or 0 if that is not known.

Those that come with Chat are in `plugins` next to this file. One of yours with the same name runs instead, and an empty folder with that name turns it off. A name that starts with a dot is off too.

## API

Programs use it at http://localhost:4100/apps/Chat/api. What is posted is JSON, with `Content-Type: application/json`, and `{}` if there is nothing to say. A failure gives `{"error"}`. Say who a message is from as it is: nothing checks that, and `user` is only for what the user wrote.

```bash
curl --json '{"role": "system", "from": {"program": "check-backup"}, "content": "The backup failed"}' http://localhost:4100/apps/Chat/api/chats/backup
```

| | |
|---|---|
| `GET /chats` | All chats, the latest first: `[{"id", "title", "time", "running", "background", "error", "unseen"}]` |
| `GET /chats?find=WORDS` | `[{"id", "text", "time", "in"}]`: the chats where all these words were said together, the latest first. `text` is a piece of that message, or empty if only the name of the chat has the words, `time` is when it was written, and `in` is the chat or the side chat that has it |
| `GET /chats/ID` | All about one, as below. One that is not there yet is empty, with the model that it would get |
| `GET /chats/ID/pictures/NAME` | A picture in `files/ID` |
| `POST /chats/ID` | A message, as in the file: `role`, which is `user` or `system`, `from`, `for`, which is `both` if you leave it out, `content` and `attached`. The agent answers, unless it is only for the user. A new id starts a chat. Send files first, as below. To tell a chat what came out of a side chat, attach `{"chat": ID}`. With `side_of`, the id of another chat, and `about`: `{"words", "time"}`, it starts a side chat of that one |
| `POST /chats/ID/files/NAME` | A file, as it is and not in JSON, with `Content-Type: application/octet-stream`. Gives its `{"path"}` |
| `POST /chats/ID/about` | Any of `title`, which is empty for none, `unseen`, and `provider` with `model` and maybe `effort`. The model is for this chat, which does not have to be there yet, and for new ones |
| `POST /chats/ID/back` | `{"time"}`: takes back a message that waits. Gives an error if it was read already |
| `POST /chats/ID/stop` | Stops the agent there, and its commands in the background |
| `POST /chats/ID/retry` | Goes on after an error |
| `POST /chats/ID/delete` | Deletes it, with its side chats |
| `GET /providers` | `{"picked", "providers": [{"id", "name", "ready"}]}`. `picked` is the `{"provider", "model", "effort"}` that new chats get, and `ready` is if it is connected |
| `GET /providers/NAME` | `{"models", "problem"}`: its models, or why it cannot list them. With `?about=MODEL`, `{"limit", "sees", "efforts"}`: the most tokens that it takes, or 0 if that is not known, if it sees pictures, and how much it can be asked to think |

`GET /chats/ID` gives an object with:

- `messages` and `waiting`, as in the files.
- `draft`, what the model wrote of its next message so far: `{"thinking", "text", "calls", "again"}`, or null. `again` is why it has to be asked again.
- `running`, `background`, which has the pids of its commands, and `error`. `connect` says that the user has to connect the provider.
- `about`: `{"title", "unseen", "provider", "model", "effort"}`.
- `sides`, its side chats: `[{"id", "running", "words", "about", "at", "talk": [{"asked", "answer"}]}]`.
- `stats`, what it took so far, and `problems`, all those of novum.
- `mark` and `from`. Ask again with `?after=MARK` to get only the messages from number `from` on, which replace those that you have from there. While the chat works, the answer comes when there is something new, or after a second.
