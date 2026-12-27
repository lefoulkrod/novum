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
