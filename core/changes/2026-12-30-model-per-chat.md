changed: Each chat has its own model, and a new one starts with the last one picked

- A chat keeps it in data/chats/<id>.json, as `{"provider": "model-ollama", "model": "..."}`. A side question uses that of its chat. The last one picked is in /home/agent/model.json, in the same form. You can change both. data/model.json and $MODEL are not used any more.
- When the model of a chat does not answer, no other one takes its place. The user is told, and picks another. Only when your own version of a built-in model tool fails, the built-in one is used, with the same model.
- In the API of Chat, `/chats/<id>/model` is the model of a chat, and `/model` that of new ones. They say `provider` and `providers` where it was `tool` and `tools`.
