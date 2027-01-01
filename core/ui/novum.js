// For views: <script src="/novum.js"></script>. The views that ship use only this too. You can do without it: it only calls the addresses below,
// and gets a message
// {novum: 1, tokens: "<the tokens that the look and /home/agent/style.css set>", open: <if it is on the page now>} from the page.
const novum = (() => {
  const app = decodeURIComponent(location.pathname.split("/")[2] ?? "");      // the address is /apps/<app>/...
  const looks = [], listening = [];
  const tokens = document.head.appendChild(document.createElement("style"));     // the tokens that the look and /home/agent/style.css set, as in the page
  const at = (file, folder = "") => `/apps/${encodeURIComponent(app)}/${folder}${encodeURIComponent(file)}`;
  const json = (value, more) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(value), ...more });
  const check = r => { if (!r.ok) throw Error(`novum: ${r.url} gave ${r.status}`); return r; };
  const post = (path, value) => fetch(path, json(value)).then(check);
  const tell = message => { parent.postMessage({ novum: 1, ...message }, "*"); return true; };

  // An error in the view is written down, so that the agent is told. It is forgotten when the view loads again, or when its files change.
  const view = `${app}/${decodeURIComponent(location.pathname.split("/").pop()).replace(/\.html$/, "")}`;      // as in the layout
  let wrong = false, reports = Promise.resolve();
  const report = problem => { reports = reports.then(() => post("/api/problems", { view, problem })).catch(() => {}); };      // one after the other
  const failed = text => {                            // true if it is written down. The first one is the cause. When novum is away, the view is not to blame
    if (!text || wrong || gone || /Failed to fetch|NetworkError|Load failed|gave 50\d/.test(text)) return false;
    wrong = true; report(text);
    return true;
  };
  report(null);
  // The browser stops what it loads when the network changes, such as when a container starts. Then the file is there, and the view loads again
  let gone = false;                                   // what goes wrong because of that is not a mistake in the view
  const tries = `tries ${view}`;                      // after five times it is something else
  addEventListener("load", () => { if (!gone) delete sessionStorage[tries]; });
  const missing = async file => {
    let there;
    gone = true;
    while (!(there = await fetch(file, { cache: "no-store" }).catch(() => null))) await new Promise(r => setTimeout(r, 1000));
    const done = +sessionStorage[tries] || 0;
    if (there.ok && done < 5) { sessionStorage[tries] = done + 1; location.reload(); return; }
    delete sessionStorage[tries]; gone = false; failed(`${file} did not load`);
  };
  addEventListener("error", e => /^(SCRIPT|LINK)$/.test(e.target.tagName) ? new URL(e.target.src || e.target.href).origin === location.origin ? missing(e.target.src || e.target.href) : failed(`${e.target.src || e.target.href} did not load`) : failed(e.message ? `${e.message} (${e.filename.split("/").pop()}:${e.lineno})` : ""), true);
  addEventListener("unhandledrejection", e => failed(String(e.reason?.stack ?? e.reason)));

  function follow(read, use) {                        // use(value) now, and each time it changes
    let last, timer, turn = 0, bad = 0, told = false;        // since when it cannot be read, and if that was written down
    const look = async () => {
      clearTimeout(timer);
      const mine = ++turn;
      let value, text;
      try {
        value = await read(); text = JSON.stringify(value); bad = 0;
        if (told) { told = wrong = false; report(null); }
      } catch (e) {                                   // the view would stay as it is, or blank, and nobody would know. It may only be a moment
        console.error(e); bad ||= Date.now();
        if (Date.now() - bad > 5000) told = failed(String(e?.stack ?? e)) || told;
      }
      if (mine === turn && value !== undefined && text !== last) {
        last = text;
        try { use(value); } catch (e) { console.error(e); failed(String(e?.stack ?? e)); }
      }
      if (mine === turn) timer = setTimeout(look, 1000);
    };
    looks.push(look);
    look();
    return look;                                      // reads again now, without waiting for the next second
  }
  let page = location.origin;                         // where the page is. Its address is not that of the views
  let open = true, seen = !document.hidden;           // if this view is on the page, and if the user can see it
  const watchers = [];
  const see = () => {
    const now = open && !document.hidden;
    if (now !== seen) { seen = now; watchers.forEach(use => use(seen)); }
  };
  document.addEventListener("visibilitychange", see);
  addEventListener("message", e => {
    if (e.source !== parent || e.data?.novum !== 1) return;
    page = e.origin;
    if (typeof e.data.open === "boolean") { open = e.data.open; see(); }
    if (typeof e.data.tokens === "string" && e.data.tokens !== tokens.textContent) tokens.textContent = e.data.tokens;
    if (typeof e.data.notify === "string") for (const [name, use] of listening) if (name === e.data.notify) use(e.data.value);
  });
  addEventListener("hashchange", () => { tell({ link: location.hash }); looks.forEach(look => look()); });      // the page keeps it for when this view loads again
  // The page's keys work inside a view too: Control and K for its command center, or Command and K on a Mac. And for its windows Alt and Shift,
  // or Control and Option on a Mac, with an arrow, W, F or T. A view that uses one of these itself keeps it, if it calls preventDefault.
  const mac = /Mac|iP(hone|ad)/.test(navigator.platform);
  addEventListener("keydown", e => {
    const find = (mac ? e.metaKey : e.ctrlKey) && !e.altKey && !e.shiftKey && e.code === "KeyK";
    const move = !e.metaKey && (mac ? e.ctrlKey && e.altKey : e.altKey && e.shiftKey) && /^(Arrow(Left|Right|Up|Down)|Key[WFT]|Digit[1-9])$/.test(e.code);
    if (e.defaultPrevented || !find && !move) return;
    e.preventDefault();
    tell({ key: e.code });
  });
  tell({ hello: 1 });

  const api = {
    // Data. These are JSON files in the folder data of the app, which the agent can read and change too.
    load: async file => {                             // the value in items.json, or null if there is no such file
      const r = await fetch(at(file, "data/"));
      return r.status === 404 ? null : check(r).json();
    },
    save: async (file, value) => void await post(at(file, "data/"), value ?? null),
    watch: (file, use) => follow(() => api.load(file), use),      // calls use(value) now, and each time the file changes

    // Programs. They are executable files in the app's own folder, or tools, in any language. They run in the app's folder.
    // const text = await novum.run("forecast", "Denver")          gives what it prints. If it fails, this throws an error with code and output.
    // const job = novum.run("build", line => show(line))          calls show with each line it prints, while it runs. await job for the end.
    // job.stop() ends the program, and so does closing the view. Keep to a few at once: a browser allows all views together 6 requests at a time.
    run: (program, ...args) => {
      const each = typeof args.at(-1) === "function" ? args.pop() : null, stop = new AbortController();
      const job = (async () => {
        let out = "", all = "", rest = "", code;
        const take = line => {
          const m = JSON.parse(line), text = m.out ?? m.err;
          if (text === undefined) { code = m.code; return; }
          all += text;
          if (m.out !== undefined) { out += text; each?.(text.replace(/\r?\n$/, "")); }
        };
        try {
          const r = await fetch(at(program), json(args.map(String), { signal: stop.signal }));
          if (!r.ok) throw Error("novum: " + (await r.json()).error);
          for (const reader = r.body.pipeThrough(new TextDecoderStream()).getReader(); ;) {
            const { value, done } = await reader.read();
            if (done) break;
            const lines = (rest + value).split("\n");
            rest = lines.pop();
            lines.forEach(take);
          }
        } catch (e) { if (stop.signal.aborted) return out; throw e; }
        if (code !== 0) throw Object.assign(Error(`${program} ${code === undefined ? "was cut off" : "ended with exit code " + code}\n${all}`), { code, output: all });
        return out;
      })();
      job.stop = () => stop.abort();
      return job;
    },

    // The API of the view's own app: what its program called start answers. For another app, use fetch, at /apps/<app>/api/<path>.
    // await novum.api("songs") gets, and await novum.api("songs", { name: "Blue" }) posts. Both give the JSON of the answer. A File or a Blob is posted as it is.
    api: (path, value) => fetch(api.address(path), value === undefined ? {}
      : value instanceof Blob ? { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: value } : json(value)).then(check).then(r => r.json()),
    address: path => `/apps/${encodeURIComponent(app)}/api/${path}`,       // for a picture, fetch, or new WebSocket(...)
    follow,                                           // follow(read, use): calls use(await read()) now, and each time it is something else. It looks every second

    // Other views, of any app
    // Opens a view, or brings it to the front: novum.show("Garden/plant"). With { fill: true } it is the whole page until it is closed. It can have a link, which says
    // what to show: novum.show("Garden/plant#quince"). That view has it in location.hash, as on any website: novum.follow(() => location.hash, draw) draws it now, and at each new one.
    show: (view, more) => tell({ show: view, ...more }),
    has: async view => {                              // if there is such a view, such as before you show one that the user may have deleted
      const [app, name] = view.split("#")[0].split("/").map(encodeURIComponent);
      return (await fetch(`/apps/${app}/views/${name}.html`)).ok;
    },
    // novum.notify("Garden/watered", "quince") tells the other views that are open now in this browser tab. Those that called novum.listen("Garden/watered", use)
    // get use("quince"). Nothing keeps it. Start the name with that of your app.
    notify: (name, value) => tell({ notify: name, value }),
    listen: (name, use) => void listening.push([name, use]),

    // The page
    view,                                             // the name of this view in the layout
    close: next => tell({ close: 1, show: next }),    // closes this view, and goes to another one if you name it
    looks: () => tell({ looks: 1 }),                  // lets the user pick a look for the page and all views
    // Opens the Secrets window, where the user adds a secret, or another one if there is one with that name: novum.secrets({ name: "github", host: "api.github.com",
    // header: "Authorization" }). Call it when the user clicks. It gives that window, which closes itself when the secret is saved. `secrets` lists what is there.
    secrets: ({ name, host, header = "Authorization" }) => {
      const at = new URL(page), look = getComputedStyle(document.documentElement).colorScheme;
      at.port = +at.port + 11; at.hash = `${look}&${new URLSearchParams({ name, host, header })}`;
      return window.open(at, "_blank", "width=520,height=560");
    },
    seen: use => { watchers.push(use); use(seen); },  // calls use(true) or use(false) now, and each time the user begins or stops seeing this view. A view that
                                                      // is not seen keeps running: in a tab behind another one, minimized, or in a page in the background
  };
  return api;
})();
