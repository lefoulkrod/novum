# novum

The barest minimum harness for an AI agent. The agent gets its own Linux computer and a shell, and builds the harness you want from there.

- **Everything is a program.** Tools, plugins and the agent loop are programs, in any language.
- **Everything can be changed.** The agent can replace anything outside a small core.
- **It corrects itself.** When the agent breaks something, it is told, and repairs it.
- **There is always a way back.** Recovery mode starts novum as it shipped.

## Start it

You need Docker, and [Ollama](https://ollama.com) signed in and listening on all addresses (`OLLAMA_HOST=0.0.0.0`).

```bash
./dev up
```

Open http://localhost:4100 and ask for something. Try "make me a shopping list I can see next to this chat".

The agent can reach the internet, your local network and your Ollama. Keep that in mind.

## How it fits together

Everything is a tool or an app. A tool is a command that runs and finishes. An app has windows on the page, called views, or a program that keeps running, or both. That program can have an API, which novum passes calls to, so apps need no ports.

| | Ships | The agent's own |
|---|---|---|
| Tools | `/core/tools` | `/root/tools` |
| Apps | `/core/apps` | `/root/apps` |

The agent can read `/core` but not change it. To replace something, it puts its own version in `/root` under the same name. Novum ships one app, Chat. It holds the chat, its history and the agent loop, so the agent can replace those too.

The core cannot be replaced: the launcher, the part that runs apps, the web server, the window system and the shell.

Drag views to dock, stack or float them, or ask the agent to. Ctrl K, or Command K on a Mac, finds views and actions. A view can also fill the whole page. The look is in `/root/style.css`.

## When something breaks

Small problems are reported to the agent, which fixes them. If novum can't start, the agent can't reply or the shell doesn't work, use recovery mode. It runs only what shipped, and keeps the agent's files so that it can repair them. It starts by itself when novum keeps stopping or its shell stops working. For anything else, press the round button at the top right, or open http://localhost:4100/?recovery.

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

## Commands

| | |
|---|---|
| Restart, keep everything | `docker restart novum` |
| Look inside | `docker exec -it novum bash` |
| Start over, delete everything it made and your keys | `docker compose down -v` |
| Run the tests | `./dev test` |
| Check the rules in AGENTS.md | `./dev check` |
| All other commands | `./dev help` |
