changed: A chat that the user opens from a search in History opens at the message that was found, and shows where the words are

- It was open at the end before. A message in a side question opens that side question.
- `GET /chats?find=<words>` of the API of Chat also gives `time` and `in`: when that message was written, and the chat or side chat that has it. With `chats.open(id, {in, time, words})` from chats.js, a view of yours can open a chat at a message.
- If you have your own version of Chat, take over chat/api, chat/chats, chats.js and views, and put your own changes back in.
