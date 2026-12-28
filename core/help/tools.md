# /root/tools: your own commands

A tool is one executable program, in any language. Its first comment says in one line what it does and how to use it. You are shown that line in every chat. Run it by its name.

Make one when you expect to need something again. A name that starts with a dot is off.

```bash
cat > /root/tools/biggest <<'EOF_TOOL'
#!/bin/sh
# biggest FOLDER: the ten largest files in a folder
find "$1" -type f -printf '%s %p\n' | sort -rn | head
EOF_TOOL
chmod +x /root/tools/biggest
biggest /root
```

These ship in /core/tools. Yours come first, so a tool of yours with the same name takes the place of a shipped one.

| | |
|---|---|
| `look FILE` | Shows you a picture |
| `ollama` | Asks the model. The loop that runs you uses it too, so your own one changes how you think. If yours fails, the shipped one is used and you are told |
| `recovery on` or `off` | Starts novum with only what shipped, or with everything again |
| `shell` | Runs a command. The loop always uses /core/tools/shell, so this one cannot be replaced |
