# novum

An AI agent with its own Linux computer. It has the barest minimum of a core, and a chat that is ready to use. The agent can change everything around the core, so it builds the harness you want from there.

- **Everything is a program.** Tools, plugins and the agent loop are programs, in any language.
- **Everything can be changed.** The agent can change anything outside a small core, also the chat and its own loop.
- **It corrects itself.** When the agent breaks something, it is told, and repairs it.
- **There is always a way back.** Recovery mode runs the built-in Chat and tools, which the agent cannot touch.

## Start it

You need Docker, and a model: [Ollama](https://ollama.com) signed in and listening on all addresses (`OLLAMA_HOST=0.0.0.0`), or a key for [Anthropic](#models).

```bash
./dev up
```

Open http://localhost:4100 and ask for something. Try "make me a shopping list I can see next to this chat".

The agent can reach the internet, your local network and your Ollama. Keep that in mind.

## How it fits together

Everything is a tool or an app. A tool is one file, a command that runs and finishes. An app has windows on the page, called views, or a program that keeps running, or both. That program can have an API, which novum passes calls and WebSockets to, so apps need no ports. A terminal or a remote desktop can be an app too.

| | |
|---|---|
| `/home/agent/tools` | The agent's tools. Novum comes with `shell`, which runs the agent's commands, `look`, which shows it a picture, and one for each service that has models |
| `/home/agent/apps` | The agent's apps. Novum comes with Chat: the chat, its history, its plugins and the agent loop |
| `/core` | The Chat and tools that novum comes with, and the core: the launcher, the part that runs apps, the web server, the window system and recovery mode. The agent can read it but not change it |

The core runs as root. All that is the agent's, such as Chat, its commands and its apps, runs as an ordinary user, `agent`. So a command such as `pkill python` cannot stop novum by accident. The agent can still do almost anything with `sudo`, such as install packages. That is no wall against an agent that means to break out.

The built-in Chat and tools run from `/core/built-in`, so a new version of novum always brings the newest. When you ask the agent to change one, it makes its own version in its home, and that runs instead. To go back, it deletes its version. Your chats stay.

After an update, ask the agent to look for updates. It reads in `/core/changes` what is new, and takes over what is useful for its own versions.

An app that needs something installed has a program called `install` in its folder. Novum runs it when the container is new. What an app saves is in the folder `data` inside it. Your chats are in `/home/agent/apps/Chat/data`.

Drag views to dock, stack or float them, or ask the agent to. Ctrl K, or Command K on a Mac, opens the command center, which finds views and actions. A view can also fill the whole page. The look is in `/home/agent/style.css`.

## Models

Pick the model under the box you type in. It answers in every chat from then on. The first one is Ollama's `$MODEL`.

For Claude, add your key in the [Secrets window](#secrets), for the address `api.anthropic.com` and in the header `X-Api-Key`. It works right after that.

Each service is one program, such as `model-ollama` and `model-anthropic`. They all take the same conversation and give the same answer, so the chat does not know which one it talks to. To use another service, ask the agent to write a program for it. It shows up in the picker. The format is in [core/help/models.md](core/help/models.md).

## When something breaks

Small problems are reported to the agent, which fixes them. Novum finds some itself, and an app reports others with the command `log`. Each has an id, and the logs in `/run/novum/logs` say when it began and when it was fixed. `novum.log` is of novum itself, and each app and each `install` has one too. If the agent can't reply, says that its commands fail, or can't repair something, start recovery mode: press the lifebuoy at the top right (if the bar is collapsed, open it with the arrow first), or open http://localhost:4100/?recovery. It runs the built-in Chat and tools, with a conversation of its own. The agent's files are not loaded, but are all still there. It is told what was wrong, and repairs it when you ask. Leave with the same button, or ask the agent to.

## Secrets

The agent never needs to see your real secrets, such as keys, passwords and tokens. They are in a second container, `novum-secrets`, and the agent gets a list with a fake token for each. All that the agent sends goes through that container, which works as a proxy: when a fake token is on its way to the service it belongs to, it puts the real one in its place. Normal programs such as `git`, `gh` and `curl` work with it.

Open the Secrets window with the button with a key on top of the page, or with Ctrl K. Give the secret a name, and say which addresses it may go to. It goes in the header `Authorization`, unless you name another. It can be any text, but not with a line break in it, because that cannot be sent. The agent can use it right away, and sees what there is with the command `secrets`.

The window is a page of `novum-secrets`, at http://localhost:4111, so your secret goes there from the browser, past the agent's container. It is a window of the browser, because a view beside it in the page could take what you type. Nothing there shows a secret again. When one expires, replace it: the fake token stays the same, so all that the agent made with it still works. The agent can reach that page too, so it could remove a secret, or add one of its own with any address. So check where a secret goes when you type it. The window fills in the addresses only if you saved them in the same browser.

The same in a terminal:

```bash
./dev secrets add github api.github.com github.com uploads.github.com
```

For a service where you sign in, make an app there first, with `http://localhost:4110/callback` as its return address. This is for Gmail:

```bash
./dev secrets login --auth "https://accounts.google.com/o/oauth2/v2/auth?access_type=offline&prompt=consent" --token https://oauth2.googleapis.com/token --scope https://www.googleapis.com/auth/gmail.readonly gmail gmail.googleapis.com
```

The sign-in is renewed by itself. `./dev secrets list` shows what is saved, and `./dev secrets remove NAME` forgets one.

- A secret goes only to the hosts you named, and only in the part of a request that logs in.
- `novum-secrets` opens only the traffic to those hosts. It passes everything else on unopened.
- The agent, and every program it runs, can do all that a secret allows. Use ones with few rights.
- Type a secret only in the Secrets window or the terminal, never in the chat or in a view. An agent that means to break out could still show you a false window, so look for `localhost:4111` in its address.
- If a service sends the secret back in an answer, the agent sees it.

## Commands

| | |
|---|---|
| Restart, keep everything | `docker restart novum` |
| See what happened | `docker exec novum cat /run/novum/logs/novum.log` |
| Look inside | `docker exec -it -u agent novum bash` |
| Start over, delete everything it made and your secrets | `docker compose down -v` |
| Run the tests | `./dev test` |
| Check the rules in AGENTS.md | `./dev check` |
| All other commands | `./dev help` |
