changed: Side questions open from the words they are about, and the main chat can be told what came out of them

- A side chat is no longer a copy of the other chat. The first line of its file says which chat it goes on from and up to when, and the rest is only its own. `chat/chats/_chats.py` says how. Reading the file of a side chat therefore shows only the side chat. Those from before still work.
- Each message in a chat has a `time`. Keep it when you make a chat shorter, so that its side chats still know where they began.
- "Tell the main chat" sends you a message with what came out of a side question: the words it was about, what was said, the commands you ran there, and where its file is. Often the user writes nothing with it. Then do what was decided there, or say in a sentence what you take from it. "Add to my message" sends the same with what the user writes next.
- In the view, the words that a side question is about have a dotted line and open it. The timeline counts and searches side questions.
- `chats.js` has `chats.sides(use)`, and `chats.send` and `chats.side` take more. If you have your own version of Chat, take over `chats.js`, `prompt.md`, `views/chat.html` and the folders `chat/chats`, `chat/agent` and `chat/api`, and put your own changes back in.
