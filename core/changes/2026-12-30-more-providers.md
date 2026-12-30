added: Providers for OpenAI, OpenRouter, Google, xAI, DeepSeek, Mistral, Groq, and anything else that works like OpenAI

- They are in /core/built-in/providers. If you made one of your own for the same service, compare them. Yours is used as long as it has the same name, and is one more if it has another.
- A provider can also say how the user connects it, with `--setup`. /core/help/providers.md has the format. Add it to those that you made.
- `ollama` has its address from /home/agent/addresses.json, such as `{"ollama": "http://host.docker.internal:11434"}`, if $OLLAMA_URL is not set. At an https address it takes a key.
