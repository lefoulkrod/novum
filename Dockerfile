FROM debian:trixie-slim

# Only what the core needs to start. The agent installs the rest itself.
RUN apt-get update && \
    apt-get install -y --no-install-recommends python3 curl ca-certificates procps tini && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /root
CMD ["tini", "--", "bash", "/core/start.sh"]
