# novum

A bare minimum harness for an AI agent. The agent gets its own Linux computer and one tool: a shell. It builds the rest of its harness itself.

## The idea

- The agent decides. The core has only the guardrails it needs, and leaves every other choice to the agent.
- The agent builds its own harness. It starts with no browser, no memory system and no sub agents. When it needs something, it makes it, and has it from then on.
- Everything is a program or a file. A tool is a program. A window on the page is a folder with a page and programs. A conversation is a text file. The agent can use any language, and everything Linux already has.

The main guardrails are these. The agent cannot change the core. When something it made breaks, the agent is told, and it can still work and repair it. You can always bring the first page back with Reset.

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
| `/root/views` | What you see on the page. Each view is a folder with its page, programs and data |
| `/root/startup` | Programs that keep running |
| `/root/plugins` | Changes to how it works at each step |

The core itself is in `core/`.

## The page

Everything on the page is a view, including the chat. Drag a tab to float it, dock it at a side or put it with other tabs. Drag the lines between views to resize them. Views load again by themselves when the agent changes them.

The agent can move views, restyle the page in `/root/style.css`, and even replace the chat with its own. Reset brings the first layout and look back, and deletes nothing. If a view hangs the page or you cannot find Reset, open http://localhost:4100/?reset.

## Commands

| | |
|---|---|
| Restart, keep everything | `docker restart novum` |
| Look inside | `docker exec -it novum bash` |
| Start over, delete everything it made | `docker compose down -v` |
| Run the tests | `python3 test.py` |
| Check the rules in AGENTS.md | `uv run check.py` |

The agent can reach the internet, your local network and your Ollama. Keep that in mind.
