added: Chat tells you when a chat is nearly full, and novum makes room in one that is too long

- Chat comes with a plugin for this, in /core/built-in/apps/Chat/plugins/nearly-full. From 80% on, it tells you at each step how full the chat is and how you make room. To do it in another way, make a plugin with the same name in your folder plugins. An empty one turns it off.
- Nothing is left out of a chat by itself. Ollama did that without a word, and is now asked not to.
- A provider ends with exit code 6 when the conversation is too long for the model. Let your own providers do so too. /core/help/providers.md says more.
- A chat that is too long for its model is on the list of problems. Novum makes room in it as a repair, and it goes on.
- The limit of a model in Ollama is now what it really has, which can be much less than it could take. It is not known before the model is loaded.
- If you have your own version of Chat, take over chat/agent/_loop.py, chat/model, chat/plugins, main.py and plugins, and put your own changes back in.
