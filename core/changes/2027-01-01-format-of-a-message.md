changed: A message in a chat says who wrote it, who it is for and what came with it, and apps and programs can send one under their own name

- /core/built-in/apps/Chat/README.md has the format. A system message without "from" and a message without "for" are mistakes, and the chat stops until it is repaired. So convert your saved chats once, and the chats that wait in `*.waiting`.
- `"for"`: `both`, `model` or `user`. What is only for you is `model`.
- `"from"`: on each system message, such as `{"app": "Garden"}`. Those of Chat itself have `{"app": "Chat"}`.
- `"attached"` takes the place of `files`, `images`, `shows`, `quote`, `from_side`, `ended` and the notes in them, and `"event"` that of `stopped`, `side` and "[stopped by the user]" in an answer. The first line of a side chat has `side_of` and no longer `from`.
- The user does not write all that is sent any more. `POST /chats/ID` takes a message in that format, and no longer `{"text"}`. Change the apps and programs that send something: if the user did not write it, it is a system message with "from". The user sees who sent it.
- In chats.js, the fourth thing that `chats.send` takes is a list of what is attached, and `chats.files` is gone.
- If you have your own version of Chat, take over chat/agent, chat/api, chat/chats, chats.js, main.py, plugins and views, and put your own changes back in.
