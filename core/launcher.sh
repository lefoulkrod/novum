#!/bin/bash
# Keeps the core running, and nothing more
log=/run/novum/logs/novum.log
write() { while IFS= read -r line || [ -n "$line" ]; do printf '%(%F %T)T %s\n' -1 "$line"; done | tee -a $log; }       # each line, with the time
while true; do
  mkdir -p ${log%/*}
  /novum/bin/python3 -I -B /core/server/main.py 2>&1 | write
  code=${PIPESTATUS[0]}
  [ $code = 75 ] && continue        # it was asked to start again
  echo "novum stopped with exit code $code, starting it again" | write
  sleep 2
done
