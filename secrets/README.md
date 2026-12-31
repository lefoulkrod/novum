# Secrets

Your keys, passwords and tokens are in a container of their own, `novum-secrets`. The agent gets a fake token for each. All that it sends goes through that container, which puts the real one in place of the fake one on its way to the service.

Add one in the Secrets window, with the key button on top of the page, or in a terminal:

```bash
./dev secrets add github api.github.com github.com uploads.github.com
./dev secrets help       # everything else
```

## Sign in to a service

Make an app at the service first, with `http://localhost:4110/callback` as its return address. For Gmail:

```bash
./dev secrets login \
  --auth "https://accounts.google.com/o/oauth2/v2/auth?access_type=offline&prompt=consent" \
  --token https://oauth2.googleapis.com/token \
  --scope https://www.googleapis.com/auth/gmail.readonly \
  gmail gmail.googleapis.com
```

The sign-in is renewed by itself.

## What it does not protect against

- The agent, and every program it runs, can do all that a secret allows. Use ones with few rights.
- If a service sends a secret back in an answer, the agent sees it.
- The agent can reach the Secrets window too. It can remove a secret, or add one with any address. It can also open the window with a name and an address filled in, as Model providers does. So check where a secret goes when you type it: the window says so above the button.
- An agent that means to break out could show you a false window. Type a secret only in the terminal, or where the address is `localhost:4111`, never in the chat or in a view.
