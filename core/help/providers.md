# /home/agent/providers: programs that ask a model

A provider is an executable program that talks to one service. Whatever runs an agent, like the loop of Chat, uses any of them in the same way, and knows nothing about the service. Your own programs can too. Those that come with novum are in /core/built-in/providers. `openai` is the one to copy for a service with an API like OpenAI's, and `ollama` is the shortest.

One in /home/agent/providers is in the picker of Chat at once. If it has the name of a built-in one and fails, the built-in one is used and you are told.

This page has all that a provider does. If you write one, go through "What to test" at the end.

## What it does

| | |
|---|---|
| `NAME --list` | Prints the names of its models, one on each line |
| `NAME --about MODEL` | Prints `{"limit": 200000, "sees": true, "efforts": ["low", "high"]}`: the most tokens the model takes, or 0 if that is not known or not known yet, if it can see pictures, or null if that is not known, and how much it can be asked to think. Without `efforts`, or with fewer than two, Chat does not let the user pick |
| `NAME MODEL < CONVERSATION` | Prints the next message as it comes, and what it took |
| `NAME --setup` | Prints what it is called, what it needs, and if it has that |
| `NAME --connect < CONFIG` | Checks what it is given, such as with `--list`, and keeps it if it works |

The first and the third are needed. One without `--about` has no known limit, and one without `--setup` works but is not in Model providers.

Once it is connected, you just run it, from any program or a terminal:

```bash
echo '{"messages": [{"role": "user", "content": "Say hello"}]}' | /core/built-in/providers/anthropic claude-haiku-5-5
```

## When it fails

It says why in its errors and ends with an exit code. The first line is for the user, in plain words and with what they can do, such as "OpenAI does not answer. Try again." What the service said comes on the lines after it. Chat shows the first line, and the rest when the user asks for it.

| Exit code | |
|---|---|
| 0 | It worked |
| 3 | The model refuses these messages, or does not know this `effort`. Something in the conversation has to change |
| 4 | It is not connected, or its token is not accepted. Chat shows a button for Model providers |
| 5 | It can work in a moment: the connection broke, or the service is busy or down |
| 6 | The conversation is too long for the model. It has to become shorter, or go to another model |
| 1, or another one | Anything else that does not go away by itself, such as an account without credit |

A provider tries once. Who runs it decides if it is run again after a 5, how often, and how long to wait before that. All that it printed until then is void. Chat waits 5, 10 and 20 seconds, and repair waits longer.

## The conversation

It is an object with `messages`, `tools` if the model may use any, and `effort` if the user picked one of its `efforts`. Without `effort`, the model thinks as much as it does by itself. This format is novum's own. A provider translates it to what its service wants.

```json
{"messages": [
  {"role": "system", "content": "You have a shell."},
  {"role": "user", "content": "What is in this folder?"},
  {"role": "assistant", "content": "I will look.", "thinking": "A simple question.",
   "tool_calls": [{"id": "call_1", "name": "shell", "arguments": {"command": "ls"}}]},
  {"role": "tool", "tool_call_id": "call_1", "tool_name": "shell", "content": "cat.png", "images": ["/home/agent/cat.png"]},
  {"role": "system", "content": "A note from a plugin."}
 ],
 "tools": [{"name": "shell", "description": "Runs a command", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}}}]}
```

- `parameters` is a JSON Schema, and `arguments` an object that fits it. A model can get that wrong, so check them before you use them.
- `images` is a list of paths, in any message. The provider loads the pictures. If the model cannot see one, the provider writes that in the text.
- A system message can be anywhere. Not every service takes one after the start, so these providers put those in `<system-message>` tags in the user's turn.
- The messages can be from other models, and somebody can have changed them. So a result can be missing, or have no `tool_call_id`.

## The answer

JSON objects, one on each line, each printed as soon as it is there:

```json
{"thinking": "A simple"}
{"thinking": " question."}
{"text": "I will "}
{"text": "look."}
{"calling": "shell"}
{"arguments": "{\"comma"}
{"arguments": "nd\": \"ls\"}"}
{"message": {"role": "assistant", "content": "I will look.", "thinking": "A simple question.", "tool_calls": [{"id": "call_1", "name": "shell", "arguments": {"command": "ls"}}]}, "usage": {"in": 100, "cached": 80, "out": 10, "service": {"prompt_tokens": 100}}}
```

- The last line has the whole message, and only that one counts. The lines before it are pieces of it, so that somebody can read along. A provider can leave them out.
- `thinking` and `text` are the next piece of the thinking and of the answer. `calling` is the name of a tool that the model begins to call, and `arguments` the next piece of what it writes for that one, as JSON. Do not run a tool before the last line is there.
- Pass over an object that has none of these. There can be more kinds later.
- An answer without the last line is not finished. If the exit code is not 0, it failed.
- `cut` is next to `message` if the model stopped before it was done, such as `"cut": "max_tokens"`. It is the reason, in the word of the service. A tool call that is not whole is left out of the message.
- `usage` is what it took, in tokens. `in` is all that the model read, `cached` the part of that which the service remembered from before, and `out` all that it wrote, also its thinking. `service` is what the service says about it, unchanged, such as its own counts or what it cost. Leave out what the service does not say, and do not guess.
- Some services want data back unchanged in the next step, such as signed thinking. A provider keeps that in the message, in `kept` under its own name, such as `"kept": {"anthropic": [...]}`. It comes back with the message.

## What the service remembers

A chat is sent whole for every step. Most services remember the start of it, and what they remember is faster and costs much less, but only up to the first thing that is different. So a provider:

- translates the same messages to the same bytes each time. Nothing in there comes from the clock or from chance.
- adds at the end, and changes nothing before it. If it must leave out old pictures, it leaves out several at a time, so that this does not change with every step.
- tells the service what to remember, if that has to be told. `anthropic` puts marks in the conversation. `openai` sends a name for the chat, made of how it begins.
- does not count on notes at the end, which are system messages after the start, to be there the next time.

`cached` in `usage` shows if it works: in the second step of a chat it should be nearly as much as the first step had in all.

## How it is connected

A provider keeps what it needs in a config file of its own, and runs no other program of novum. Those that come with novum have it in /home/agent/providers under their name, such as `openai.json`:

```json
{"token": "novum-openai-...", "address": "http://192.168.1.20:1234/v1"}
```

`token` is the fake one that `secrets` lists. It works like the real one, and stays the same when the user replaces the secret. `address` is only there if the service is not at the usual one.

`NAME --connect` reads such an object. What is not in it stays as it was, and `null` takes it away. If it does not work, the provider fails as usual and keeps what it had:

```bash
echo '{"address": "http://192.168.1.20:11434"}' | /core/built-in/providers/ollama --connect
```

`NAME --setup` prints what the user needs for that. It asks nobody, so `ready` only says that the provider was connected, and not that the service answers:

```json
{"name": "OpenAI", "about": "GPT", "ready": false,
 "secret": {"host": "api.openai.com", "header": "Authorization", "page": "https://platform.openai.com/api-keys"}}
```

- `name` is what the user sees, and `about` a few words, or nothing.
- `secret` is the one that it needs: the only host that it is for, which must be the one that the program calls, and the header that it goes in. `page` is where the user makes one. Leave `secret` out if it needs none.
- If the user has to say where the service is, there is also `address`: `{"now": "", "example": "http://192.168.1.20:1234/v1", "about": "For LM Studio, vLLM and the like."}`. `now` is the one that it has, and `usual` one to begin with. The secret is then for the host of that address, and the user can leave it out.

Model providers is the app that does this with the user: it asks for the secret, gives its fake token to `--connect`, and lets the user pick a model. A view opens it with `novum.show("Providers/main")`. The rest works without it. The model that new chats begin with is in /home/agent/model.json, and the one that repair uses in /home/agent/apps/repair/data/model.json.

## What to test

- `--list`, `--about` and `--setup` before and after `--connect`, and `--connect` with a wrong token: the exit code is 4, and what it had is still there.
- A question without `tools`, and one that needs a tool. Then the same messages with the answer and the result of the tool added.
- A conversation of another model, with a call that has no result and a result that has no call.
- A picture, also with a model that cannot see it.
- A conversation that is too long: the exit code is 6, and the service leaves nothing out by itself.
- A service that is not there: it ends with 5 after one try.
- The second step of a long chat: `cached` is most of `in`.
