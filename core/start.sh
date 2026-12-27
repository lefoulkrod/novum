#!/bin/bash
while true; do
  python3 -I -B /core/core.py 2>&1 | tee -a /root/core.log
  echo "core stopped, starting it again" | tee -a /root/core.log
  sleep 2
done
