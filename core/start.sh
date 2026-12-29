#!/bin/bash
# Trust the proxy, so that it can put keys in what programs send. Browsers have a list of their own.
for _ in {1..50}; do [ -f /proxy/proxy.pem ] && break; sleep 0.2; done
if cp /proxy/proxy.pem /usr/local/share/ca-certificates/novum-proxy.crt; then
  update-ca-certificates > /dev/null 2>&1
  mkdir -p /etc/firefox/policies /etc/chromium/policies/managed
  echo '{"policies": {"Certificates": {"Install": ["/proxy/proxy.pem"]}}}' > /etc/firefox/policies/policies.json
  echo "{\"CACertificates\": [\"$(grep -v -- ----- /proxy/proxy.pem | tr -d '\n')\"]}" > /etc/chromium/policies/managed/novum.json
fi

# Keep the core running. If it stops soon after it started, three times in a row, start with only the originals.
log=/run/novum/logs/novum.log recovery=/run/novum/internal/recovery/why
say() { echo "$(date '+%F %T') $*" | tee -a $log; }
fails=0
while true; do
  began=$SECONDS
  mkdir -p ${log%/*} ${recovery%/*}
  /novum/bin/python3 -I -B /core/core.py 2>&1 | tee -a $log
  code=${PIPESTATUS[0]}
  [ $code = 75 ] && continue        # it was asked to start again
  say "novum stopped with exit code $code, starting it again"
  if [ $((SECONDS - began)) -lt 60 ]; then fails=$((fails + 1)); else fails=1; fi
  if [ $fails -ge 3 ] && [ ! -e $recovery ]; then
    why="Novum stopped $fails times, each time soon after it started."
    { echo "$why The end of $log:"; tail -n 20 $log | tail -c 1200; } > $recovery       # more would not fit in problems.json
    say "recovery mode is turned on. $why"
    fails=0
  fi
  sleep 2
done
