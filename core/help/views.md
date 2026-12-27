# /root/views: windows on the user's page

A view is a folder with an index.html. The folder's name is its title. It opens by itself, and loads again by itself when you change its pages or programs. Keep all it needs in its folder, so that it works in another novum when the folder is copied there.

A view's folder can also hold programs, in any language. The page runs one with `await novum.run("play", "jazz")` and gets what it prints. You can run the same programs yourself. Use this when a page needs the computer. You do not need a server.

Data goes in .json files in the folder. The page and you can both read and change them.

```bash
mkdir -p /root/views/Disk && cd /root/views/Disk
cat > space <<'EOF_PROGRAM'
#!/bin/sh
df -h --output=avail /root | tail -1
EOF_PROGRAM
chmod +x space
cat > index.html <<'EOF_PAGE'
<!doctype html>
<meta charset="utf-8">
<link rel="stylesheet" href="/novum.css">
<body style="padding: 16px">
<p>Free space: <b id="space"></b></p>
<label><input type="checkbox" id="done"> I cleaned up</label>
<script src="/novum.js"></script>
<script>
const space = document.querySelector("#space"), done = document.querySelector("#done");
novum.run("space").then(text => space.textContent = text, error => space.textContent = error.message);
novum.watch("state.json", value => done.checked = value?.done ?? false);
done.onchange = () => novum.save("state.json", { done: done.checked });
</script>
EOF_PAGE
```

- /core/novum.js lists every function: programs with live output, data, the chats, and opening views.
- /novum.css gives a view the look of the page.
- To check a view, open http://localhost:4109/Disk/ in a browser of your own. The whole page is http://localhost:4100. See chats.md for how to look at a screenshot.
- Chat and History are views too, in /core/views. To replace one, copy it to /root/views under another name, change the copy, and put that in the layout. See layout.md.
- An app that brings its own server can listen on 0.0.0.0, on a port from 4101 to 4108. Its view is a folder with only a file called url, which holds http://localhost:<port>. Touch the file to load it again.
- A name that starts with a dot is off.
