fixed: when a chat is nearly full, the agent gets one command that makes room, and keeps what the user said. Before, it could damage its chat, or end it without a word

- It is told so once, and not again right after it made room.
- Chat shows an error if a model gives an empty answer.
- A line in the file of a chat that is not JSON is still left out, and now you are told about it.
