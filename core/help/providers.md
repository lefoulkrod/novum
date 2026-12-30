# /home/agent/providers: programs that ask a model

A provider is a program that talks to one service, such as Ollama or Anthropic. Whatever runs an agent, like the loop of Chat, uses any of them in the same way, and knows nothing about the service. Your own programs can too. These come with novum, in /core/built-in/providers:

| | |
|---|---|
| `ollama` | Models of Ollama, at $OLLAMA_URL |
| `anthropic` | Claude. It finds its key with `secrets`. One in /home/agent/keys/anthropic comes first |

To add a service, make an executable program in /home/agent/providers. It is in the picker of Chat at once. One with the name of a built-in one runs instead of it. If that fails, the built-in one is used and you are told.

## What it does

| | |
|---|---|
| `NAME --list` | Prints the names of its models, one on each line |
| `NAME --about MODEL` | Prints `{"limit": 200000, "sees": true}`: the most tokens the model takes, or 0 if that is not known, and if it can see pictures |
| `NAME MODEL < CONVERSATION` | Prints the next message as it comes, and what it cost |

If it fails, it says why in its errors and ends with an exit code. The first line is for the user, in plain words and with what they can do, such as "Ollama does not answer. Check that it is running." What the service said comes on the lines after it. Chat shows the first line, and the rest when the user asks for it. Code 3 means that the model refuses these messages, so that asking again does not help.

```bash
echo '{"messages": [{"role": "user", "content": "Say hello"}]}' | /core/built-in/providers/ollama MODEL
```

## The conversation

It is an object with `messages`, and `tools` if the model may use any. This format is novum's own. A provider translates it to what its service wants.

```json
{"messages": [
  {"role": "system", "content": "You have a shell."},
  {"role": "user", "content": "What is in this folder?"},
  {"role": "assistant", "content": "I will look.", "thinking": "A simple question.",
   "tool_calls": [{"id": "call_1", "function": {"name": "shell", "arguments": {"command": "ls"}}}]},
  {"role": "tool", "tool_call_id": "call_1", "tool_name": "shell", "content": "cat.png", "images": ["/home/agent/cat.png"]},
  {"role": "system", "content": "A note from a plugin."}
 ],
 "tools": [{"type": "function", "function": {"name": "shell", "description": "Runs a command", "parameters": {"type": "object"}}}]}
```

- `images` is a list of paths, in any message. The provider loads the pictures. If the model cannot see one, the provider writes that in the text.
- A system message can be anywhere. Not every service takes one after the start, so these providers put those in `<system-message>` tags in the user's turn.
- The messages can be from other models, and somebody can have changed them. So a result can be missing, or have no `tool_call_id`.

## The answer

JSON objects, one on each line, each printed as soon as it is there:

```json
{"thinking": "A simple"}
{"thinking": " question."}
{"text": "One "}
{"text": "picture."}
{"message": {"role": "assistant", "content": "One picture.", "thinking": "A simple question."}, "time": 1767000000.0, "seconds": 2.5, "tokens_in": 100, "tokens_out": 10}
```

- The last line has the whole message, and only that one counts. The lines before it are pieces of it, so that somebody can read along. A provider can leave them out.
- `thinking` and `text` are the next piece of the thinking and of the answer. What the model wants to run is only in the message.
- `{"again": true}` means that the connection broke and the provider asks again, so the pieces until there are void.
- Pass over an object that has none of these. There can be more kinds later.
- An answer without the last line is not finished. If the exit code is not 0, it failed.
- `time` is when it began. `tokens_in` counts all that the model read, also what the service had remembered.
- Some services want data back unchanged in the next step, such as signed thinking. A provider keeps that in the message, in `kept` under its own name, such as `"kept": {"anthropic": [...]}`. It is stored with the message and comes back in it. Every provider uses only its own.
