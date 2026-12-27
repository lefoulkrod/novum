# /root/startup: programs that keep running

Each is one executable file. It runs when the computer starts, and as soon as you add or change it. If it fails, it is started again. If it ends with exit code 0, it is done. Its output is in /root/startup/<name>.log. A name that starts with a dot is off.

/root is kept if the container is rebuilt, but installed packages are lost. So a startup program can install what it needs first.

```bash
cat > /root/startup/disk-log <<'EOF_STARTUP'
#!/bin/bash
# Install jq if it is gone. Then note the free space every minute.
command -v jq >/dev/null || (apt-get update -qq && apt-get install -y -qq jq) || exit 1
while true; do
  df --output=avail /root | tail -1 | jq -c '{free: .}' >> /root/disk.jsonl
  sleep 60
done
EOF_STARTUP
chmod +x /root/startup/disk-log
```
