# /core/tools/model-…: programs that ask a model

A model tool is a program that talks to one service, such as Ollama or Anthropic. Whatever runs an agent, like the loop of Chat, uses any of them in the same way, and knows nothing about the service. Your own programs can too. These ship:

| | |
|---|---|
| `model-ollama` | Models of Ollama, at $OLLAMA_URL |
| `model-anthropic` | Claude. It needs a key in /root/keys/anthropic, which can be a fake token |

To add a service, make an executable program in /root/tools whose name starts with `model-`. It is in the picker of Chat at once. To change one that ships, copy it to /root/tools under the same name. If yours fails, one that ships is used and you are told.

## What it does

| | |
|---|---|
| `model-x --list` | Prints the names of its models, one on each line |
| `model-x --about MODEL` | Prints `{"limit": 200000, "sees": true}`: the most tokens the model takes, or 0 if that is not known, and if it can see pictures |
| `model-x MODEL < CONVERSATION` | Prints the next message, and what it cost |

If it fails, it says why in its errors and ends with an exit code. Code 3 means that the model refuses these messages, so that asking again does not help.

```bash
echo '{"messages": [{"role": "user", "content": "Say hello"}]}' | model-ollama "$MODEL"
```

## The conversation

It is an object with `messages`, and `tools` if the model may use any. This format is novum's own. A model tool translates it to what its service wants.

```json
{"messages": [
  {"role": "system", "content": "You have a shell."},
  {"role": "user", "content": "What is in this folder?"},
  {"role": "assistant", "content": "I will look.", "thinking": "A simple question.",
   "tool_calls": [{"id": "call_1", "function": {"name": "shell", "arguments": {"command": "ls"}}}]},
  {"role": "tool", "tool_call_id": "call_1", "tool_name": "shell", "content": "cat.png", "images": ["/root/cat.png"]},
  {"role": "system", "content": "A note from a plugin."}
 ],
 "tools": [{"type": "function", "function": {"name": "shell", "description": "Runs a command", "parameters": {"type": "object"}}}]}
```

- `images` is a list of paths, in any message. The model tool loads the pictures. If the model cannot see one, the tool writes that in the text.
- A system message can be anywhere. Not every service takes one after the start, so the shipped tools put those in `<system-message>` tags in the user's turn.
- The messages can be from other models, and somebody can have changed them. So a result can be missing, or have no `tool_call_id`.

## The answer

```json
{"message": {"role": "assistant", "content": "One picture."}, "time": 1767000000.0, "seconds": 2.5, "tokens_in": 100, "tokens_out": 10}
```

- `time` is when it began. `tokens_in` counts all that the model read, also what the service had remembered.
- Some services want data back unchanged in the next step, such as signed thinking. A model tool keeps that in the message under its own name, such as `"model-anthropic": [...]`. It is stored with the message and comes back in it. Every tool uses only its own.
