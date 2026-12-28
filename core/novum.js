// For views: <script src="/novum.js"></script>. The core's own views, Chat and History, use only this too. You can do without it:
// it only calls the addresses below, and gets a message {novum: 1, open: "<chat id>", tokens: "<the tokens that /root/style.css sets>"}
// from the page when the user opens a chat or the style changes.
const novum = (() => {
  const alone = parent === window;                    // opened by itself, not inside the page
  let open = alone ? location.hash.slice(1) || null : null;   // the chat the user has open: "" is a new one, null is not known yet
  const looks = [];
  const tokens = document.head.appendChild(document.createElement("style"));     // the tokens that /root/style.css sets, as in the page
  const at = file => location.pathname.split("/").slice(0, 2).join("/") + "/" + encodeURIComponent(file);
  const json = (value, more) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(value), ...more });
  const check = r => { if (!r.ok) throw Error(`novum: ${r.url} gave ${r.status}`); return r; };
  const get = path => fetch(path).then(check).then(r => r.json());
  const post = (path, value) => fetch(path, json(value)).then(check);
  const sideOf = id => id.match(/^(.+)_side_\w+$/)?.[1];      // the chat that a side chat was asked in
  const tell = message => { if (!alone) parent.postMessage({ novum: 1, ...message }, "*"); return true; };

  function follow(read, use) {                        // use(value) now, and each time it changes
    let last, timer, turn = 0;
    const look = async () => {
      clearTimeout(timer);
      const mine = ++turn;
      try {
        const value = await read(), text = JSON.stringify(value);
        if (mine === turn && value !== undefined && text !== last) { last = text; use(value); }
      } catch (e) { console.error(e); }
      if (mine === turn) timer = setTimeout(look, 1000);
    };
    looks.push(look);
    look();
    return look;                                      // reads again now, without waiting for the next second
  }
  addEventListener("message", e => {
    if (alone || e.source !== parent || e.data?.novum !== 1) return;
    if (typeof e.data.tokens === "string" && e.data.tokens !== tokens.textContent) tokens.textContent = e.data.tokens;
    if (e.data.open === open) return;
    open = e.data.open;
    looks.forEach(look => look());
  });
  // The page's keys work inside a view too: Control and K for its launcher, or Command and K on a Mac. And for its windows Alt and Shift,
  // or Control and Option on a Mac, with an arrow, W, F or T. A view that uses one of these itself keeps it, if it calls preventDefault.
  const mac = /Mac|iP(hone|ad)/.test(navigator.platform);
  addEventListener("keydown", e => {
    const find = (mac ? e.metaKey : e.ctrlKey) && !e.altKey && !e.shiftKey && e.code === "KeyK";
    const move = !e.metaKey && (mac ? e.ctrlKey && e.altKey : e.altKey && e.shiftKey) && /^(Arrow(Left|Right|Up|Down)|Key[WFT])$/.test(e.code);
    if (alone || e.defaultPrevented || !find && !move) return;
    e.preventDefault();
    tell({ key: e.code });
  });
  tell({ hello: 1 });

  const none = { id: "", messages: [], waiting: [], running: false, error: null, problems: {}, stats: {} };
  const api = {
    // Data. These are JSON files in the view's own folder, which the agent can read and change too.
    load: async file => {                             // the value in items.json, or null if there is no such file
      const r = await fetch(at(file));
      return r.status === 404 ? null : check(r).json();
    },
    save: async (file, value) => void await post(at(file), value ?? null),
    watch: (file, use) => follow(() => api.load(file), use),      // calls use(value) now, and each time the file changes

    // Programs. They are executable files in the view's own folder, or tools in /root/tools, in any language. They run in the view's folder.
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

    // Chats
    chats: use => follow(async () =>                  // calls use([{id, title, running, open, side}, ...]) now, and at each change
      (await get("/api/chats")).map(c => ({ ...c, open: c.id === open, side: sideOf(c.id) })), use),     // side: the chat that a side chat belongs to
    chat: (use, other) => (other || tell({ follows: 1 })) && follow(async () => {     // the same for the open chat: {id, messages, waiting, running, error, problems, stats}
      if (alone) open ??= (await get("/api/chats")).find(c => !sideOf(c.id))?.id ?? "";
      const id = other ? other() : open;              // with other, a function that gives a chat's id, it follows that chat. It gives back a function that reads again now.
      return id ? { id, ...await get("/api/chats/" + id) } : id === "" ? none : undefined;
    }, use),
    send: async (text, chat = open) => {              // sends the agent a message from the user, in the open chat, in "new" or in a chat's id
      const id = chat && chat !== "new" ? chat
        : new Date().toISOString().slice(0, 19).replace(/\D/g, "") + "-" + Math.random().toString(36).slice(2, 6);
      await post("/api/chats/" + id, { text });
      if (id !== chat) api.open(id); else looks.forEach(look => look());
    },
    side: async (text, chat = open) => {              // asks something apart from a chat: starts a side chat, a copy of it that goes its own way, and gives its id.
      const id = `${chat}_side_${Date.now().toString(36)}`;       // Its messages after the one with "side" are its own. The chat it came from does not change.
      await post("/api/chats/" + id, { text, from: chat });
      looks.forEach(look => look());
      return id;
    },
    picture: (message, number, chat = open) =>        // the address of a picture: which message in the chat, and which of its images
      `/api/chats/${chat}/pictures/${message}/${number}`,
    stop: async (chat = open) => void await post(`/api/chats/${chat}/stop`, {}),   // stops the agent in that chat
    open: chat => {                                   // shows a chat, in the view that uses novum.chat. "" is a new, empty one
      open = chat;
      tell({ open });
      looks.forEach(look => look());
    },

    // The page
    show: view => tell({ show: view }),               // opens a view, or brings it to the front
  };
  return api;
})();
