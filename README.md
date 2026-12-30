# novum

A super slim agent harness that you and your agent evolve into whatever you want.

Novum has very few opinions. It gives the agent a computer, a page to put things on and a chat to start from. The agent builds the rest, in the way it works best.

- **Everything is a program.** In Linux, small programs do one thing each and work together. Here, tools, model providers and the agent loop itself are all programs, in any language. To change how novum works, the agent writes or edits one.
- **Tiny core.** If the agent can build it, it isn't in the core.
- **Nothing else is fixed.** The chat and tools it comes with are a starting point. Keep them, change them or replace them.
- **Hard to break for good.** Novum repairs itself when something breaks, also the chat, and asks you only what it cannot know.
- **[Secrets stay secret.](secrets/README.md)** The agent uses your keys without seeing them.

## Start

On a Mac with an Apple chip, [download the app](https://github.com/lefoulkrod/novum/releases/latest/download/Novum.dmg). It needs no Docker.

Anywhere else you need Docker. With both you need an AI model: a key for Anthropic, OpenAI, Google, OpenRouter or another service, or your own Ollama. With Docker, start Ollama with `OLLAMA_HOST=0.0.0.0`, so that novum can reach it.

```bash
git clone https://github.com/lefoulkrod/novum && cd novum
./dev up
```

Open http://localhost:4100, connect the model and ask for something.

The agent can reach the internet and your local network.

## Work on it

```bash
./dev test       # run all the tests
./dev check      # only check the rules in AGENTS.md
./dev down       # stop it and keep everything
./dev help       # everything else
```
