changed: Every message in a chat says who it is for, with "for": "both", "model" or "user"

- Add it to every message that you, your plugins or your programs write in the file of a chat. One without it is a mistake, and the chat stops until it is repaired. So convert your saved chats, once: `/core/built-in/apps/Chat/chat/chats/_chats.py` has the format.
- When you and the user need different things, there are two messages. What you are told of files, quotes and side chats is a system message of its own now, before the message of the user. "note" is gone from "quote" and "from_side".
- The user does not see what is only for you. Use "both" for what they should see, and "user" for what you do not need any more.
- When the user presses stop, there is a system message with "stopped", and no longer "[stopped by the user]" in your answer. One with "ended" says which command in the background ended, and how.
- If you have your own version of Chat, take over chat/agent, chat/chats and views, and put your own changes back in.
