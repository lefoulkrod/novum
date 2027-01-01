# Chat

An agent with a shell and eyes, its conversations, and two views: `chat` and `history`. It answers in them, and goes on when the user has closed them.

`main.py` reads the settings and connects the packages in `chat`. `chats.js` is what the views share: all they can ask of the API.

## Data

All of it is in /home/agent/apps/Chat/data, also when the built-in Chat runs.

| | |
|---|---|
| `chats/ID.jsonl` | A chat, with one message in JSON on each line |
| `chats/ID.json` | What is known about it: `provider` and `model`, `title` if the user gave it a name, and `unseen` if it finished and the user has not opened it since |
| `chats/ID.waiting` | Messages that the agent has not read yet. Their `notes` are what the model is told before them |
| `files/ID/` | What the user sent in it, and copies of pictures. They are deleted with the chat |
| `plugins/` | What you add to every chat. See below |
| `steps.jsonl` | What each answer of a model took |
| `background/` | The commands that run in the background |

### A message

```json
{"role": "user", "for": "both", "content": "What about sage?", "time": 1798819573751}
```

It has the format in /core/help/providers.md, and more:

- `role` says who wrote it. `user` is only for the user. `system` is for what you, your programs or novum add.
- `for` says who gets it, and every message has it: `both`, `model` or `user`. When the model and the user need different things, there are two messages. With files, the user sees them in their own message, and a system message before it tells the model where they are.
- `time` is when it was added, in milliseconds.
- `images` are the paths of pictures that the model is shown, and `files` of all that the user sent with it.
- `shows` is `{path: copy}`, for the pictures in an answer.
- `quote` is `{"words", "time"}`: words of this chat that the user quotes, and the time of a message near them.
- `ended` is `{"pid", "status"}`, when a command in the background ended.
- `stopped` is where the user pressed stop.

You can edit a chat, also your own while you work in it. Keep every line, because a line that is gone is gone for the user too. One that is not JSON is left out, and is a problem that you are told of.

### Making room

A model takes only so much. This makes room in a chat that is nearly full or too long. The model then sees only what the user said, and your summary of the rest. The user still sees all of it.

```bash
sed -i '/"role": *"user"/!s/"for": *"both"/"for": "user"/' FILE
python3 -c 'import json, sys; print(json.dumps({"role": "system", "for": "both", "content": sys.stdin.read()}))' >> FILE <<'EOF'
SUMMARY
EOF
```

### A side chat

`ID_side_LETTERS.jsonl` is a question about another chat. Its first line is no message, but `{"from": "ID", "until": TIME, "words", "about"}`: it knows what that chat had until then, the words that it is about, and the time of a message near them. The message with `side` is where its own begin. When the user tells the other chat what came out of it, that message has `from_side`.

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

Programs use it at http://localhost:4100/apps/Chat/api. What is posted is JSON, with `Content-Type: application/json`, and `{}` if there is nothing to say. A failure gives `{"error"}`.

```bash
curl --json '{"text": "Is the backup done?"}' http://localhost:4100/apps/Chat/api/chats/backup
```

| | |
|---|---|
| `GET /chats` | All chats, the latest first: `[{"id", "title", "time", "running", "background", "error", "unseen"}]` |
| `GET /chats?find=WORDS` | `[{"id", "text", "time", "in"}]`: the chats where all these words were said together, the latest first. `text` is a piece of that message, or empty if only the name of the chat has the words, `time` is when it was written, and `in` is the chat or the side chat that has it |
| `GET /chats/ID` | `{"messages", "waiting", "running", "background", "error", "connect", "stats", "problems"}`. `background` has the pids of its commands. `connect` says that the user has to connect the provider |
| `GET /chats/ID/draft?after=MARK` | Waits for something new in a chat that works: `{"running", "mark", "draft"}`. `draft` is what the model wrote of its next message: `{"at", "thinking", "text", "calls", "again"}`, or null |
| `GET /chats/ID/sides` | Its side chats: `[{"id", "running", "words", "about", "at", "talk": [{"asked", "answer"}]}]` |
| `GET /chats/ID/pictures/MESSAGE/NUMBER` | One of the `images` of a message. Both count from 0 |
| `GET /chats/ID/shows/MESSAGE/NUMBER` | One of the `shows` of a message |
| `POST /chats/ID` | `{"text"}`: a message from the user. A new id starts a chat. It can have `files` and `images`, paths of what was sent before, and `quote`: `{"words", "time", "said"}`, where `said` is if they are yours. With `from`, the id of another chat, and `about`: `{"words", "time"}`, it starts a side chat of that one. With `side`, the id of a side chat, it tells this chat what came out of that |
| `POST /chats/ID/files/NAME` | A file, as it is and not in JSON, with `Content-Type: application/octet-stream`. Gives its `{"path"}` |
| `POST /chats/ID/back` | `{"time"}`: takes back a message that waits. Gives an error if it was read already |
| `POST /chats/ID/stop` | Stops the agent there, and its commands in the background |
| `POST /chats/ID/again` | Goes on after an error |
| `POST /chats/ID/title` | `{"title"}`: gives it a name. An empty one takes that away |
| `POST /chats/ID/seen` | The user has it open |
| `POST /chats/ID/delete` | Deletes it, with its side chats |
| `GET /chats/ID/model`, `GET /model` | What answers there, or in new chats: `{"provider", "model", "effort", "providers"}` |
| `POST /chats/ID/model`, `POST /model` | `{"provider", "model", "effort"}`: picks it for that chat and for new ones, or only for new ones |
| `GET /providers` | `[{"id", "name", "ready"}]`. `ready` is if it is connected |
| `GET /model/PROVIDER` | `{"models", "problem"}`: its models, or why it cannot list them. With `?about=MODEL`, `{"limit", "sees", "efforts"}`: the most tokens that it takes, or 0 if that is not known, if it sees pictures, and how much it can be asked to think |
| `GET /views/APP/VIEW` | `{"there"}`: if there is such a view |
