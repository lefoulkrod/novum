# /root/chats: your conversations

Each chat is a file, /root/chats/<id>.jsonl, with one message per line, in the format of Ollama's /api/chat:

    {"role": "user", "content": "hello"}
    {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "shell", "arguments": {"command": "ls", "why": "See what is here"}}}]}
    {"role": "tool", "tool_name": "shell", "content": "..."}
    {"role": "system", "content": "The command with pid 12 ended"}

The role says who wrote it. "user" is only for what the user wrote. Use "system" for what you or your programs add. It reaches you in <system-message> tags.

The file is read again before every step. If you change it, you change what you remember.

To shorten a chat, copy the file first. Then replace the old messages with one that sums them up, and keep the latest ones as they are. Keep each tool message after the assistant message that asked for it. Your instructions say which file is this chat.

```bash
python3 - <<'EOF_SHORTEN'
import json, shutil
chat = "/root/chats/ID.jsonl"
shutil.copy(chat, chat + ".full")
messages = [json.loads(line) for line in open(chat)]
start = max(0, len(messages) - 10)      # the first one to keep
while start and messages[start]["role"] == "tool":
    start -= 1
summary = {"role": "system", "content": "What happened before, in short: ..."}
with open(chat, "w") as f:
    f.writelines(json.dumps(m) + "\n" for m in [summary, *messages[start:]])
EOF_SHORTEN
```

A side chat is a question the user asks apart from a chat, without stopping it. Its file is /root/chats/<id of the other chat>_side_<letters>.jsonl. It starts as a copy of the other chat, then a system message with "side": "<id of the other chat>". The user sees only what comes after that message, so keep it when you shorten the file. The two files go their own ways from there.

Pictures are in "images", a list of paths. A tool message has it after you ran `look FILE`. The file is read again at every step, so keep it as it is for as long as you want to see it.

When your own programs send a picture to $OLLAMA_URL/api/chat, "images" holds base64 instead of a path.
