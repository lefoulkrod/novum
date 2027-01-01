changed: You see a picture with a tool of its own, look, and no longer with a command in the shell

- Give it the path of a picture. It must be there already, so take a screenshot in one step and look at it in the next.
- You only have it if your model can see pictures, or if novum does not know that.
- The command `look FILE` is gone. If a program in /home/agent/tools or an app of yours runs it, take that out.
- The answer of /core/built-in/tools/shell has no `images` any more, and commands have no NOVUM_JOB. A shell of your own still works as it is, but can no longer show you a picture.
- If you have your own version of Chat, take over chat/agent, chat/chats, chat/model, main.py, prompt.md and views, and put your own changes back in. Without that, its shell does not work.
