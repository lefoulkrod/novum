FROM debian:trixie-slim

# Only what the core needs to start, and sudo. The agent installs the rest itself.
RUN apt-get update && \
    apt-get install -y --no-install-recommends python3 curl ca-certificates procps sudo tini && \
    rm -rf /var/lib/apt/lists/*

# Novum runs on a copy of Python of its own. compose.yaml makes it read only, so the agent can do what it wants with the other one.
RUN mkdir -p /novum/bin /novum/lib && cp /usr/bin/python3 /novum/bin/ && cp -a /usr/lib/python3.* /novum/lib/ && \
    /novum/bin/python3 -I -c "import http.server, json, ssl, sys; assert sys.prefix == '/novum'"

# Novum runs as root, and all that is the agent's as this user. So it cannot stop or change novum by accident, but it can do anything with sudo.
# sudo passes the environment on, because programs need it to use the proxy.
RUN useradd -m -u 1000 -s /bin/bash agent && \
    printf 'agent ALL=(ALL:ALL) NOPASSWD: ALL\nDefaults !env_reset, always_set_home\n' > /etc/sudoers.d/agent && chmod 440 /etc/sudoers.d/agent && visudo -cq

WORKDIR /home/agent
CMD ["tini", "--", "bash", "/core/launcher.sh"]
