# What novum comes with: your own version, and updates

Chat, some tools and the providers of models come with novum. They are in /core/built-in, and run from there. You cannot change those, but you can have your own version of any of them. It runs instead, as long as it is there:

| Built in | Your own version |
|---|---|
| /core/built-in/apps/Chat | /home/agent/apps/Chat, once it has a program `start` or a folder `views` |
| /core/built-in/tools/NAME | /home/agent/tools/NAME, if it is executable |
| /core/built-in/providers/NAME, which asks a model | /home/agent/providers/NAME, if it is executable |

What Chat saves is in /home/agent/apps/Chat/data, whichever version runs: every chat with its model, and your plugins. That folder is not a part of a version. Never delete it with one.

## Make your own version

Copy it, then change the copy. Only do that for what a plugin or a tool with another name cannot do, because from then on you have to look for updates yourself.

```bash
[ -e /home/agent/changes-seen ] || ls /core/changes > /home/agent/changes-seen       # up to where you know what changed
cp /core/built-in/tools/look /home/agent/tools/
mkdir -p /home/agent/apps/Chat && cp -r /core/built-in/apps/Chat/. /home/agent/apps/Chat/
```

Chat starts again when its version changes, and you go on after that. For how to try a changed Chat first, see apps.md.

## Go back to the built-in one

Delete your version, or move it somewhere else if you may want it again. The built-in one runs at once. For Chat, keep the data:

```bash
rm /home/agent/tools/look
cd /home/agent/apps/Chat && find . -mindepth 1 -maxdepth 1 ! -name data -exec rm -r {} +
```

## When the user asks to look for updates

What has no version of your own is always the newest already. For the rest, /core/changes has one file for each change of novum, the oldest first. The first line says what kind it is: added, changed, fixed, removed, or internal, which is nothing that you would notice.

1. See what is new to you: `cd /core/changes && ls | grep -vxFf /home/agent/changes-seen | xargs -r cat`. Without that file, read all of them.
2. Some ask something of you, such as to move a file. Do that.
3. Compare each version of your own with the built-in one, such as with `diff -r -x data /core/built-in/apps/Chat /home/agent/apps/Chat`. Take over what is useful, and keep what you changed on purpose. If nothing of your own is left in it, delete it.
4. Run `ls /core/changes > /home/agent/changes-seen`, and tell the user what is new and what you took over.
