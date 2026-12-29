# /root/tools: your own commands

A tool is one executable program, in any language, or a folder with one. Its first comment says in one line what it does and how to use it. You are shown that line in every chat. Run it by its name.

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

## A tool that needs something installed

Make it a folder, with a program called `run`, which is the tool, and one called `install`:

    /root/tools/transcribe/
      run         # its first comment is what you are shown
      install

This is an example of `install`. It works in the same way in the folder of an app.

    #!/bin/sh
    set -e
    apt-get update && apt-get install -y ffmpeg python3-venv
    python3 -m venv .venv && .venv/bin/pip install faster-whisper

- Novum runs it when it is new or changed, and when the computer was rebuilt. It can run again when all is there already, so let it work then too. It starts in its folder.
- Do not run it by hand, because it is already running. What it prints is in /run/novum/logs/transcribe-tool-install.log, or <name>-install.log for an app, and the last line there is its exit code. If it fails you are told, and it runs again when you change it or `touch` it. Only one runs at a time. So keep it plain, without loops that try again, and let its output be seen. The tool is a command a second or two after you made the folder, but may not work before its install is done.
- Put packages of a language in the folder itself, such as in `.venv` or `node_modules`. Then two tools can use different versions. Packages of the system, from apt-get, are shared by all. If two need different ones of those, find another way for one of them.
- `run` can be started from any folder. Its own is `$(dirname "$0")`.
- What you installed in the shell works too, until the computer is rebuilt. If a tool or an app needs it, write it in its `install`.

## What is there already

These came with novum. Those in /root/tools are yours to change, and `original restore NAME` puts one back.

| | |
|---|---|
| `look FILE` | Shows you a picture |
| `shell` | Runs a command for a loop, and answers in JSON. The loop that runs you uses it for every command. If yours stops working, novum starts in recovery mode, where the original runs |
| `model-ollama`, `model-anthropic` | Ask a model. The loop that runs you uses them too. See models.md |

These are in /core/tools, and cannot be changed:

| | |
|---|---|
| `keys` | Lists the keys you can use, as fake tokens. `keys NAME` prints one, such as in `curl -H "Authorization: Bearer $(keys github)"` |
| `original` | Lists what came with novum and what you changed, and puts originals back |
| `recovery on` or `off` | Starts novum with only the originals, or with everything again |
