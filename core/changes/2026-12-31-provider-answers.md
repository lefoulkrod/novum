changed: Providers have a simpler format for tools, show a command while the model writes it, say what an answer took, and leave it to you to ask again

If you have a provider, change it like this. /core/help/providers.md has all of it, and what to test.

- A tool is `{"name", "description", "parameters"}` and a call `{"id", "name", "arguments"}`, without `type` and `function` around them. The messages in saved chats are the same, so change your plugins and programs that read `tool_calls`.
- Exit code 5 is for what can work in a moment, such as a busy service or a connection that broke. Ask the service only once: `{"again": true}` is gone. Chat waits 5, 10 and 20 seconds, asks again, and says so to the user. A program of yours that runs a provider has to do that itself.
- `{"calling": "shell"}` and `{"arguments": "..."}` are pieces of a tool call while the model writes it. Chat shows them.
- `usage` is next to `message`, with `in`, `cached`, `out` and `service`. `tokens_in`, `tokens_out`, `time` and `seconds` are gone from what a provider prints. In steps.jsonl of Chat, there are also `tokens_cached` and `service`.
- `cut` is next to `message` when the model stopped too early. Chat writes that in the text.
- The services remember more of a chat, which is faster and costs less. A picture that you look at is copied to the files of the chat, so that it stays the same there when you change the file.
