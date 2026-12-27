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
| `/root/views` | What you see on the page. Each view is a folder with its page, programs and data |
| `/root/startup` | Programs that keep running |
| `/root/plugins` | Changes to how it works at each step |

It cannot edit the harness, which is in `core/`.

## The page

Everything on the page is a view, including the chat. Views load again by themselves when the agent changes them.

- Open: the search box on top finds views and actions. Type a part of a name and press Enter. Ctrl K opens it from anywhere, or Command K on a Mac.
- Move: drag a tab, or the strip beside the tabs for all of them. Spots appear where it can dock: around the middle of a view, and at the four sides of the page. An outline shows exactly where it will land. Dropped anywhere else, it floats as a window. Dropped on other tabs, it joins them.
- Windows: a window pushed against the left or right side of the page takes that half, or a quarter near a corner. It stops against the sides and against other windows, unless Alt is held. It can be minimized to a button in the bar on top. Tile the windows puts them side by side.
- Resize: drag the lines between views, or the sides of a window. Double click a line to make both sides the same size.
- Menus: right click a tab, a strip, a line or the empty page. Double click a strip to fill the page, and Escape to go back. A middle click on a tab closes it. A closed view opens again where it was.
- Keys, with Alt and Shift held, or Control and Option on a Mac: the arrows move the view to a side, a half or a corner, up fills the page, down goes back or minimizes. W closes, F floats or docks, T tiles.

The agent can move views, restyle the page in `/root/style.css`, and even replace the chat with its own. The look is a list of named values at the top of `core/novum.css`, such as `--color-accent` and `--radius-md`. The page, the chat and the history use only those, so changing one changes it everywhere. Tokens set in a `:root` rule in `/root/style.css` also reach every view. Reset, in the search box, brings the first layout and look back, and deletes nothing. For ten seconds after it, the bar on top has a button that undoes it. If a view hangs the page or you cannot find Reset, open http://localhost:4100/?reset.

## Commands

| | |
|---|---|
| Restart, keep everything | `docker restart novum` |
| Look inside | `docker exec -it novum bash` |
| Start over, delete everything it made | `docker compose down -v` |
| Run the tests | `python3 test.py` |
| Check the rules in AGENTS.md | `uv run check.py` |

The agent can reach the internet, your local network and your Ollama. Keep that in mind.
