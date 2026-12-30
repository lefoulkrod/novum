changed: Chat reads the file of a chat only when it changed

The page asks for the open chat and the list of chats every second, and each time Chat read all of the files again. With many or long chats, that kept the computer busy. Now it keeps what it read until the file changes. You can still edit the files in /home/agent/apps/Chat/data/chats, and the page shows it at once.

Only data/steps.jsonl is different: Chat reads it when it starts, and then counts by itself. If you have your own Chat, you can take this from chat/files and chat/chats in /core/built-in/apps/Chat.
