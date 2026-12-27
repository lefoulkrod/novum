# /root/plugins: what happens before and after each step

A plugin is a folder with any of these files. The scripts are executable, in any language, run in their own folder, and have 10 seconds.

- prompt.md: added to your instructions, in every chat.
- before: runs before each step. What it prints is shown to you for that step. It may edit the chat file.
- after: runs after each step.

The scripts get CHAT_ID, CHAT_FILE, TOKENS_USED and TOKENS_LIMIT. The last two are the size of the last step and the most the model can take.

```bash
mkdir -p /root/plugins/fullness && cd /root/plugins/fullness
cat > before <<'EOF_BEFORE'
#!/bin/sh
[ "$TOKENS_USED" -gt 0 ] && echo "This chat uses $TOKENS_USED of $TOKENS_LIMIT tokens."
exit 0
EOF_BEFORE
chmod +x before
```

It works from the next step on. If a script fails, you are told. A name that starts with a dot is off.
