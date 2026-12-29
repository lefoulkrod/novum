# /home/agent/tools: your own commands

A tool is one executable file, in any language. Its first comment says in one line what it does and how to use it. You are shown that line in every chat. Run it by its name.

Make one when you expect to need something again. A name that starts with a dot is off.

```bash
cat > /home/agent/tools/biggest <<'EOF_TOOL'
#!/bin/sh
# biggest FOLDER: the ten largest files in a folder
find "$1" -type f -printf '%s %p\n' | sort -rn | head
EOF_TOOL
chmod +x /home/agent/tools/biggest
biggest /home/agent
```

When a tool needs a package that is not there, install it. Packages are lost when the computer is rebuilt, so then you do that again.

## What is there already

These came with novum. Those in /home/agent/tools are yours to change, and `original restore NAME` puts the built-in version of one back.

| | |
|---|---|
| `look FILE` | Shows you a picture |
| `shell` | Runs a command for a loop, and answers in JSON. The loop that runs you uses it for every command. If yours stops working, ask the user to start recovery mode, where the built-in one runs |
| `model-ollama`, `model-anthropic` | Ask a model. The loop that runs you uses them too. See models.md |

These are in /core/tools, and cannot be changed:

| | |
|---|---|
| `keys` | Lists the keys you can use, as fake tokens. `keys NAME` prints one, such as in `curl -H "Authorization: Bearer $(keys github)"` |
| `log` | `log TEXT` writes in the log, `log --problem TEXT` reports a problem and prints its id, and `log --fixed ID` says that it is gone. See apps.md |
| `original` | Lists what came with novum and what you changed, and puts the built-in version back |
| `recovery off` | Ends recovery mode, so that novum runs with everything again |
