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
./dev up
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

## Keys

The agent never needs to see your real keys. They are in a second container, the proxy, and the agent gets a fake token for each. When it sends a fake token to the service it belongs to, the proxy puts the real key in its place. Normal programs such as `git`, `gh` and `curl` work with it.

```bash
./dev proxy add github api.github.com github.com uploads.github.com
```

It asks for the key and gives you the fake token. Tell the agent about it in the chat, such as "use this token for GitHub: novum-github-…".

For a service where you sign in, make an app there first, with `http://localhost:4110/callback` as its return address. This is for Gmail:

```bash
./dev proxy login --auth "https://accounts.google.com/o/oauth2/v2/auth?access_type=offline&prompt=consent" --token https://oauth2.googleapis.com/token --scope https://www.googleapis.com/auth/gmail.readonly gmail gmail.googleapis.com
```

The proxy renews the sign-in by itself. `./dev proxy list` shows what is saved, and `./dev proxy remove NAME` forgets one.

- A key goes only to the hosts you named, and only in the part of a request that logs in.
- The proxy opens only the traffic to those hosts. It passes everything else on unopened.
- The agent can do all that a key allows. Use keys with few rights.
- If a service sends the key back in an answer, the agent sees it.

## The page

Everything on the page is a view, including the chat. Views load again by themselves when the agent changes them.

- Open: the search box on top finds views and actions. Type a part of a name and press Enter. Ctrl K opens it from anywhere, or Command K on a Mac.
- Move: drag a tab, or the strip beside the tabs for all of them. Spots appear where it can dock: around the middle of a view, and at the four sides of the page. An outline shows exactly where it will land. Dropped anywhere else, it floats as a window. Dropped on other tabs, it joins them.
- Windows: a window pushed against the left or right side of the page takes that half, or a quarter near a corner. It stops against the sides and against other windows, unless Alt is held. It can be minimized to a button in the bar on top. Tile the windows puts them side by side.
- Resize: drag the lines between views, or the sides of a window. Double click a line to make both sides the same size.
- Menus: right click a tab, a strip, a line or the empty page. Double click a strip to fill the page, and Escape to go back. A middle click on a tab closes it. A closed view opens again where it was.
- Keys, with Alt and Shift held, or Control and Option on a Mac: the arrows move the view to a side, a half or a corner, up fills the page, down goes back or minimizes. W closes, F floats or docks, T tiles.

The chat shows one turn at a time: what you asked, what the agent did, and what it answered. The turns before are under Earlier. Select words in the chat to ask about them in a side question. It is answered beside the chat, and the chat goes on as it was.

The agent can move views, restyle the page in `/root/style.css`, and even replace the chat with its own. The look is a list of named values at the top of `core/novum.css`, such as `--color-accent` and `--radius-md`. The page, the chat and the history use only those, so changing one changes it everywhere. Tokens set in a `:root` rule in `/root/style.css` also reach every view. Reset, in the search box, brings the first layout and look back, and deletes nothing. For ten seconds after it, the bar on top has a button that undoes it. If a view hangs the page or you cannot find Reset, open http://localhost:4100/?reset.

## Commands

| | |
|---|---|
| Restart, keep everything | `docker restart novum` |
| Look inside | `docker exec -it novum bash` |
| Start over, delete everything it made and your keys | `docker compose down -v` |
| Run the tests | `./dev test` |
| Check the rules in AGENTS.md | `./dev check` |
| All other commands | `./dev help` |

The agent can reach the internet, your local network and your Ollama. Keep that in mind.
