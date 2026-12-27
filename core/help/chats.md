# /root/chats: your conversations

Each chat is a file, /root/chats/<id>.jsonl, with one message per line, in the format of Ollama's /api/chat:

    {"role": "user", "content": "hello"}
    {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "shell", "arguments": {"command": "ls"}}}]}
    {"role": "tool", "tool_name": "shell", "content": "..."}
    {"role": "system", "content": "The command with pid 12 ended"}

The role says who wrote it. "user" is only for what the user wrote. Use "system" for what you or your programs add. It reaches you in <system-message> tags.

The file is read again before every step. If you change it, you change what you remember.

To see a picture, such as a screenshot, add a message with its path. You see it on your next step. Your instructions say which file is this chat.

```bash
python3 - <<'EOF_LOOK'
import json
chat = "/root/chats/ID.jsonl"
message = {"role": "system", "content": "the screenshot I took", "images": ["/root/shot.png"]}
open(chat, "a").write(json.dumps(message) + "\n")
EOF_LOOK
```

To shorten a chat, copy the file first. Then replace the old messages with one that sums them up, and keep the latest ones as they are. Keep each tool message after the assistant message that asked for it.

When your own programs send a picture to $OLLAMA_URL/api/chat, "images" holds base64 instead of a path.
