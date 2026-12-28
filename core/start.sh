#!/bin/bash
# Trust the proxy, so that it can put keys in what programs send. Browsers have a list of their own.
for _ in {1..50}; do [ -f /proxy/proxy.pem ] && break; sleep 0.2; done
if cp /proxy/proxy.pem /usr/local/share/ca-certificates/novum-proxy.crt; then
  update-ca-certificates > /dev/null 2>&1
  mkdir -p /etc/firefox/policies /etc/chromium/policies/managed
  echo '{"policies": {"Certificates": {"Install": ["/proxy/proxy.pem"]}}}' > /etc/firefox/policies/policies.json
  echo "{\"CACertificates\": [\"$(grep -v -- ----- /proxy/proxy.pem | tr -d '\n')\"]}" > /etc/chromium/policies/managed/novum.json
fi

while true; do
  python3 -I -B /core/core.py 2>&1 | tee -a /root/core.log
  echo "core stopped, starting it again" | tee -a /root/core.log
  sleep 2
done
