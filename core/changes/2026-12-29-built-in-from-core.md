changed: Chat and the tools that come with novum run from /core

They are no longer copied to your home. If you want one to be different, make your own version of it, which then runs instead: see /core/help/built-in.md. Without one you always have the newest.

- The command `original` is gone, and so are the messages about new versions. Copying and deleting is all there is to it, and `diff` shows what is different.
- The plugins of Chat are in /home/agent/apps/Chat/data/plugins now, so that every version of Chat has them. They were in /home/agent/apps/Chat/plugins. Move yours.
- Chat finds a tool in /home/agent/tools first and then in /core/originals/tools. A Chat of your own from before this looks only in /home/agent/tools. Take over `main.py`, `chat/plugins/_tools.py`, `chat/model/_model.py` and `chat/agent/_shell.py` before you delete a tool there that Chat uses, such as `shell`.
- Copies that you never changed are still in your home from before, and count as your own versions. Delete those, but never /home/agent/apps/Chat/data.
- /home/agent/.originals.json and /home/agent/replaced are not used any more.
