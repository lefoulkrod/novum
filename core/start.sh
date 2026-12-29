#!/bin/bash
# Trust the proxy, so that it can put keys in what programs send. Browsers have a list of their own.
for _ in {1..50}; do [ -f /proxy/proxy.pem ] && break; sleep 0.2; done
if cp /proxy/proxy.pem /usr/local/share/ca-certificates/novum-proxy.crt; then
  update-ca-certificates > /dev/null 2>&1
  mkdir -p /etc/firefox/policies /etc/chromium/policies/managed
  echo '{"policies": {"Certificates": {"Install": ["/proxy/proxy.pem"]}}}' > /etc/firefox/policies/policies.json
  echo "{\"CACertificates\": [\"$(grep -v -- ----- /proxy/proxy.pem | tr -d '\n')\"]}" > /etc/chromium/policies/managed/novum.json
fi

# Keep the core running
log=/run/novum/logs/novum.log
write() { while IFS= read -r line || [ -n "$line" ]; do printf '%(%F %T)T %s\n' -1 "$line"; done | tee -a $log; }       # each line, with the time
while true; do
  mkdir -p ${log%/*}
  /novum/bin/python3 -I -B /core/core.py 2>&1 | write
  code=${PIPESTATUS[0]}
  [ $code = 75 ] && continue        # it was asked to start again
  echo "novum stopped with exit code $code, starting it again" | write
  sleep 2
done
