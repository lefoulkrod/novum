# /home/agent/apps: windows, and programs that keep running

An app is a folder. It has views, which are windows on the user's page, or a program that keeps running, or both. Keep all it needs in its folder, so that it works in another novum when the folder is copied there. A name that starts with a dot is off.

| In the folder | What it is |
|---|---|
| `views/<name>.html` | A view. In the layout it is called `<app>/<name>`, and on its tab is its `<title>`. If there is only one, call it main |
| `install` | An executable program that installs what the app needs. It runs before `start` |
| `start` | An executable program that keeps running, also when the views are closed |
| Other programs | A view runs one with `await novum.run("play", "jazz")` and gets what it prints. It ends when the view closes |
| `data` | What the app saves. A view reads and changes the `.json` files in it with `novum.load` and `novum.save`, and you can too |

A view opens by itself, and loads again by itself when you change its pages or the app's programs. A change in `data` does not do that.

```bash
mkdir -p /home/agent/apps/Disk/views && cd /home/agent/apps/Disk
cat > start <<'EOF_START'
#!/novum/bin/python3
# Notes the free space every minute, and answers GET /space with all it noted.
import http.server, json, os, shutil, socketserver, threading, time
noted = []       # to keep something, write it in the folder data. It is there already
class Answer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        data = json.dumps(noted).encode()
        self.send_response(200 if self.path == "/space" else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)
    def address_string(self): return "novum"        # a socket file has no address
class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer): daemon_threads = True
threading.Thread(target=Server(os.environ["NOVUM_SOCKET"], Answer).serve_forever, daemon=True).start()
while True:
    noted.append({"time": time.time(), "free": shutil.disk_usage("/home/agent").free})
    time.sleep(60)
EOF_START
chmod +x start
cat > views/main.html <<'EOF_PAGE'
<!doctype html>
<meta charset="utf-8">
<title>Disk</title>
<link rel="stylesheet" href="/novum.css">
<body style="padding: 16px">
<p>Free space: <b id="space"></b></p>
<label><input type="checkbox" id="done"> I cleaned up</label>
<script src="/novum.js"></script>
<script>
const space = document.querySelector("#space"), done = document.querySelector("#done");
novum.follow(() => novum.api("space"), all => space.textContent = Math.round(all.at(-1).free / 1e9) + " GB");
novum.watch("state.json", value => done.checked = value?.done ?? false);
done.onchange = () => novum.save("state.json", { done: done.checked });
</script>
EOF_PAGE
```

## The program called start

- It runs as soon as it is there, and again when it changes. If it ends with exit code 0, it is done. If it fails, what it started is ended too, and it is started again. After three times in a row you are told why, and it waits until you change it or run `touch start`. What it prints is in /run/novum/logs/<app>.log, with the time before each line. The log goes on when the app starts again.
- Only a change of the file `start` itself starts it again. After you change another file that it uses, run `touch start`.
- To have an API, answer HTTP on the socket file in $NOVUM_SOCKET. You need no port. Novum passes on /apps/<app>/api/<path> as /<path>, and an answer can come in parts. In a view use `novum.api("<path>")`, and for another app `fetch("/apps/<app>/api/<path>")`. From the shell, or from a program of another app, use http://localhost:4100/apps/<app>/api/<path>.
- A WebSocket works too, for what goes both ways all the time, such as a terminal or a remote desktop: `new WebSocket(novum.address("<path>"))` in a view. Novum only passes the bytes on, so the app answers it with a library. Many servers can listen on a socket file by themselves, such as `websockify --unix-listen "$NOVUM_SOCKET"`, which turns any port or socket of this computer into a WebSocket. That is all a VNC viewer such as noVNC needs.
- If the app has an `install`, `start` waits until that is done. An app that runs already goes on meanwhile, and starts again after it.

## What went wrong

Only the app itself knows some of what goes wrong in it, such as a key that is not accepted any more. Let it say so, with the command `log`:

```sh
log "fetched the forecast"                              # only a line in the log of the app
id=$(log --problem "the API key was rejected")          # you are told about it too, until it is fixed
log --fixed "$id"
```

- The same text again, while that problem is open, gives the same id. So leave out what changes each time, such as the time or a count.
- When the app starts again, what it reported is cleared. It reports it again if it is still so.
- Your tools and the programs that a view runs can use it too. If an app runs them, it is in the log of that app.
- You are told by itself when `start` or `install` fails, or a view has an error. If you are not at work then, novum repairs it.

## The program called install

Packages are lost when the computer is rebuilt. An app that needs some has a program called `install` in its folder, such as:

    #!/bin/sh
    set -e
    sudo apt-get update && sudo apt-get install -y ffmpeg python3-venv
    python3 -m venv .venv && .venv/bin/pip install faster-whisper

- Novum runs it when it is new or changed, and when the computer was rebuilt. It can run again when all is there already, so let it work then too. It starts in its folder.
- Do not run it by hand, because it is already running. What it prints is in /run/novum/logs/<app>-install.log, and the last line there is its exit code. If it fails you are told, and it runs again when you change it or `touch` it. Only one runs at a time. So keep it plain, without loops that try again, and let its output be seen.
- Put packages of a language in the folder itself, such as in `.venv` or `node_modules`. Then two apps can use different versions. Packages of the system, from apt-get, are shared by all. If two need different ones of those, find another way for one of them.
- If the app relies on one of your tools, install what that tool needs here too.
- What you installed in the shell works too, until the computer is rebuilt. If an app needs it, write it in its `install`.

## Views

- /core/ui/novum.js lists every function: programs with live output, data, the APIs, and what views tell each other.
- /novum.css gives a view the look of the page.
- A view keeps running when the user cannot see it, such as in a tab behind another one. If it does something heavy all the time, such as a live chart, a video or an animation, pause that meanwhile: `novum.seen(yes => yes ? play() : pause())`.
- To check a view, open http://localhost:4109/apps/Disk/views/main.html in a browser of your own. The whole page is http://localhost:4100. To see a screenshot, run `look FILE`.
- A view cannot open a port of this computer, because the user's browser is on another one. Everything goes through the app's API.

An app cannot be called `repair`: that is the name of the one that repairs the others.

## Chat

Chat comes with novum, and it is an app like yours: the chat, the list of chats, and the loop that runs you. For much of what you may want of it, a plugin is enough. They are in /home/agent/apps/Chat/data/plugins, and /core/built-in/apps/Chat/chat/plugins/_plugins.py says what they can do.

For the rest, make your own version, in /home/agent/apps/Chat. How to do that, how to go back to the built-in one and how to look for updates is in built-in.md. When you change its views, they load again at once. The loop does not, so first try what you changed in a second one, which leaves your chats alone:

    NOVUM_SOCKET=/tmp/try.sock NOVUM_DATA=/tmp/try /home/agent/apps/Chat/start        # and ask it something: curl --unix-socket /tmp/try.sock http://x/chats

Then run `touch /home/agent/apps/Chat/start`. You start again, and your work goes on after that. If it does not run, novum repairs it, or puts the built-in one back.

Chat needs no `install`. If you give yours one, nobody can talk to you until that is done, or at all if it fails. So keep what a plugin needs out of it. If that is missing after a rebuild, you are told that the plugin fails, and can install it again.

A program can wake you with a message: `curl -H 'Content-Type: application/json' -d '{"text": "It is 8 AM"}' http://localhost:4100/apps/Chat/api/chats/<id>`. A new id starts a new chat.

If you build another agent, put /core/help/start-here.md at the start of its instructions. It says what novum is.
