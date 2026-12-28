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

These came with novum. Those in /root/tools are yours to change, and `original restore NAME` puts one back.

| | |
|---|---|
| `look FILE` | Shows you a picture |
| `model-ollama`, `model-anthropic` | Ask a model. The loop that runs you uses them too. See models.md |

These are in /core/tools, and cannot be changed:

| | |
|---|---|
| `original` | Lists what came with novum and what you changed, and puts originals back |
| `recovery on` or `off` | Starts novum with only the originals, or with everything again |
| `shell` | Runs a command. The loop always uses /core/tools/shell |
