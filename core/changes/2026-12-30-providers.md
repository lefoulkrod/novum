changed: What asks a model is called a provider, and has a folder of its own

- `model-ollama` and `model-anthropic` are now /core/built-in/providers/ollama and anthropic. Yours belong in /home/agent/providers, without `model-` in the name. You are not told of them in every chat any more, and they are not found by name in the shell. /core/help/providers.md has the rest.
- Move your own there, and change the names in /home/agent/model.json and in data/chats/<id>.json of Chat, where it says which model a chat has.
- What a provider keeps for itself in a message is now in `kept`, such as `"kept": {"anthropic": [...]}`, where it was `"model-anthropic": [...]`.
