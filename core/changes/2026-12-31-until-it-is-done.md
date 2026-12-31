changed: Chat shows that you are working until all that you run in the background is done, and Stop ends that too

- What you do after a command in the background ends is in the turn that the user is in. It does not start a new one, and nothing of the message about it is shown as if the user wrote it.
- End a command in the background that you do not need any more. Until then the chat says "Working". Something that has to run all the time belongs in an app.
- "background" of a chat in the API has the pids of those commands.
- When there is more to read under what the user sees, a button goes there.
- If you have your own version of Chat, take over chat/agent, chat/api, chats.js and views, and put your own changes back in.
