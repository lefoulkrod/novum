added: The user can name a chat and delete it, in History

- The name is in data/chats/<id>.json, as `{"title": "..."}`, beside the messages in <id>.jsonl. You can set it too. Without one, a chat is called after its first words.
- A deleted chat is gone for good, with its side questions. If you were working in it, you stop. A command that runs in the background goes on, and you are not told when it ends.
- The API of Chat has `POST /chats/<id>/title` and `POST /chats/<id>/delete`.
