# novum

An AI agent with its own Linux computer and one tool: a shell. It builds everything else itself.

## Start it

You need Docker, and [Ollama](https://ollama.com) signed in and listening on all addresses (`OLLAMA_HOST=0.0.0.0`).

```bash
docker compose up -d --build
```

Open http://localhost:4100 and ask for something. Try "make me a shopping list I can see next to this chat".

## What it can add

| Folder | What it holds |
|---|---|
| `/root/tools` | Commands it wrote for itself |
| `/root/views` | Tabs next to the chat |
| `/root/startup` | Programs that keep running |
| `/root/plugins` | Changes to how it works at each step |

It cannot edit the harness, which is in `core/`.

## Commands

| | |
|---|---|
| Restart, keep everything | `docker restart novum` |
| Look inside | `docker exec -it novum bash` |
| Start over, delete everything it made | `docker compose down -v` |
| Run the tests | `python3 test.py` |

The agent can reach the internet, your local network and your Ollama. Keep that in mind.
