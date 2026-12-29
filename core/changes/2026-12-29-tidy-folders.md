changed: The folders in /core are arranged in a new way, so some paths are different

| Before | Now |
|---|---|
| /core/originals | /core/built-in |
| /core/novum.js, /core/novum.css, /core/index.html, /core/layout.json, /core/windows | in /core/ui |
| /core/core.py and /core/novum | /core/server, which starts with main.py |
| /core/start.sh | /core/launcher.sh |

/core/help, /core/changes and /core/tools are where they were. So are the addresses that views use, such as /novum.js and /novum.css.

- Look for the old paths in what you made: `grep -rnE '/core/(originals|windows|novum|core\.py|start\.sh|index\.html|layout\.json)' /home/agent/apps /home/agent/tools`. Change those in programs. Old chats can stay as they are.
- A version of your own of Chat or of `shell` has the old path in it. In Chat it is `CORE / "originals"` in main.py. Until you change that to `CORE / "built-in"`, it finds only the tools in /home/agent/tools.
- The box that Ctrl K opens is called the command center now. If your style.css names `#launcher`, that is `#command-center`.
