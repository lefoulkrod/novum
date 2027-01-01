# /home/agent/apps: windows, and programs that keep running

An app is a folder. Keep all it needs in there, so that it works in another novum when the folder is copied. A name that starts with a dot is off.

| In the folder | What it is |
|---|---|
| `README.md` | How to use and change the app, in about a screen: what it is for, what is in `data`, its API, and what one has to know. Write one for each app, and keep it right when you change the app |
| `views/<name>.html` | A window, called a view. Its `<title>` is on the tab. If there is only one, call it main |
| `start` | An executable program that keeps running, also when the views are closed |
| `install` | An executable program that installs what the app needs |
| Other programs | A view can run them |
| `data` | What the app saves. Views read and write `.json` files here, and you can too |

/core/ui/novum.js lists all that a view can do: run programs, save data, call the API of the app, ask the user for a secret, open other views and notify them. /novum.css gives it the look of the page.

```bash
mkdir -p /home/agent/apps/Disk/views && cd /home/agent/apps/Disk
cat > start <<'EOF_START'
#!/novum/bin/python3
# Answers GET /space with the free space
import http.server, json, os, shutil, socketserver
class Answer(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"free": shutil.disk_usage("/home/agent").free}).encode())
    def address_string(self): return "novum"        # a socket file has no address
socketserver.ThreadingUnixStreamServer(os.environ["NOVUM_SOCKET"], Answer).serve_forever()
EOF_START
chmod +x start
cat > views/main.html <<'EOF_PAGE'
<!doctype html>
<meta charset="utf-8">
<title>Disk</title>
<link rel="stylesheet" href="/novum.css">
<p>Free space: <b id="space"></b></p>
<script src="/novum.js"></script>
<script>
novum.follow(() => novum.api("space"), now => document.querySelector("#space").textContent = Math.round(now.free / 1e9) + " GB");
</script>
EOF_PAGE
```

## Views

- A view opens by itself, and loads again when its page or a program of the app changes. A change in `data` does not do that.
- It runs in the user's browser, on another computer, so it cannot open a port of yours. Everything goes through the app's API.
- To check one, open http://localhost:4109/apps/Disk/views/main.html in a browser of your own. The whole page is http://localhost:4100. Your look tool shows you a screenshot of it, if your model can see pictures.

- Views of any app open each other with a link: `novum.show("Garden/plant#quince")`. What is after the # says what to show, and is in `location.hash` of that view.
- `novum.notify("Garden/watered", "quince")` tells the views that are open now, and `novum.listen("Garden/watered", use)` hears it. Nothing keeps it, so save what must stay in `data` or with the API.

## start

- For an API, answer HTTP on the socket file in $NOVUM_SOCKET, not on a port. WebSockets work too.
- A view calls it with `novum.api("space")`. Everything else on your computer uses http://localhost:4100/apps/Disk/api/space.
- It starts again when the file `start` changes. After a change in another file that it uses, run `touch start`.
- If it fails three times in a row you are told, and it waits for a change. If it ends with exit code 0, it is done.

## install

- Novum runs it, before `start`, when it is new or changed and when the computer was rebuilt. So do not run it yourself, and let it work when all is there already.
- Use `sudo apt-get` for packages of the system, which all apps share. Put those of a language in the folder, such as in `.venv`.

## What went wrong

- You are told when `start` or `install` fails, or a view has an error. What they print is in /run/novum/logs, as `<app>.log` and `<app>-install.log`.
- For what only the app knows, use `log --problem`. When the app starts again, its problems are cleared.
- An app cannot be called `repair`. That one comes with novum.
