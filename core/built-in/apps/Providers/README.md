# Model providers

Where the user connects a service that has models, such as Anthropic or Ollama, and picks a model. It has one view, `main`, and no program that keeps running.

`providers` is the program that the view runs. Its first comment says what it can do. /core/help/providers.md says what a provider is, and how you make one. Yours is in this view at once.

## Data

It saves nothing of its own. Each provider keeps its own config in /home/agent/providers, such as `openai.json`. The picked model is in /home/agent/model.json for new chats, and in /home/agent/apps/repair/data/model.json for repairs.
