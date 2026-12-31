changed: A program that crashes no longer leaves a file called core with all its memory in it, which could be hundreds of megabytes

- Delete the old ones: `rm -f /home/agent/core /home/agent/core.[0-9]*`.
- To look into a crash, run `ulimit -c unlimited` first, in the same command.
