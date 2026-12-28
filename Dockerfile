FROM debian:trixie-slim

# Only what the core needs to start. The agent installs the rest itself.
RUN apt-get update && \
    apt-get install -y --no-install-recommends python3 curl ca-certificates procps tini && \
    rm -rf /var/lib/apt/lists/*

# Novum runs on a copy of Python of its own. compose.yaml makes it read only, so the agent can do what it wants with the other one.
RUN mkdir -p /novum/bin /novum/lib && cp /usr/bin/python3 /novum/bin/ && cp -a /usr/lib/python3.* /novum/lib/ && \
    /novum/bin/python3 -I -c "import http.server, json, ssl, sys; assert sys.prefix == '/novum'"

WORKDIR /root
CMD ["tini", "--", "bash", "/core/start.sh"]
