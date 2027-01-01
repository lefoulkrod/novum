// The chats, for a view of Chat: <script src="/novum.js"></script><script src="/apps/Chat/chats.js"></script>. It uses only novum.js and the API of Chat.
const chats = (() => {
  // What is after the # in the address of Chat/chat says which chat is open. Nothing is a new one. A message in it can follow, by its time, and words to
  // look for there: <chat>/<time>/<words>. With the id of a side chat, that one is open beside its chat.
  const HERE = novum.view === "Chat/chat";
  const link = () => { const [id, time, words = ""] = location.hash.slice(1).split("/"); return { id, chat: sideOf(id) ?? id, time: +time, words: new URLSearchParams("words=" + words).get("words") }; };
  let told = "";                                      // another view hears from Chat/chat which one is open
  const open = () => HERE ? link().chat : told;
  const call = (path, value) => novum.api("chats" + path, value);
  const sideOf = id => id.match(/^(.+)_side_\w+$/)?.[1];      // the chat that a side chat was asked in
  const none = { id: "", messages: [], waiting: [], running: false, background: [], error: null, problems: [], stats: {} };
  const looks = [], again = () => looks.forEach(look => look());
  const follow = (read, use) => { const look = novum.follow(read, use); looks.push(look); return look; };
  const tell = () => novum.notify("Chat/opened", open());
  if (HERE) {
    addEventListener("hashchange", tell);
    novum.listen("Chat/which", tell); tell();         // either of them can load first
    novum.listen("Chat/deleted", chat => { if (chat === open()) location.replace("#"); });
  } else {
    novum.listen("Chat/opened", chat => { told = chat; again(); });
    novum.notify("Chat/which");
  }
  novum.listen("Providers/picked", again);
  // What the user sends is kept as it is. The agent also sees a picture, in a smaller copy if it is large or of a kind that models do not take.
  const SMALL = ".small.jpg", SEEN = /^image\/(png|jpeg|gif|webp)$/, SIDE = 2000, BYTES = 1.5e6;
  async function toSee(file) {                        // null if it is not a picture that the browser can read
    const picture = /^image\//.test(file.type) && await createImageBitmap(file).catch(() => null);
    if (!picture) return null;
    const { width, height } = picture, scale = Math.min(1, SIDE / Math.max(width, height));
    if (scale === 1 && file.size <= BYTES && SEEN.test(file.type)) return file;
    const canvas = Object.assign(document.createElement("canvas"), { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) }), to = canvas.getContext("2d");
    to.fillStyle = "white"; to.fillRect(0, 0, canvas.width, canvas.height); to.drawImage(picture, 0, 0, canvas.width, canvas.height);
    return new Promise(use => canvas.toBlob(use, "image/jpeg", 0.9));
  }
  async function upload(id, all) {
    const files = [], images = [], put = async (name, content) => (await call(`/${id}/files/${encodeURIComponent(name)}`, content)).path;
    for (const file of all) {
      const path = await put(file.name, file), seen = await toSee(file);
      files.push(path);
      if (seen) images.push(seen === file ? path : await put(path.split("/").pop() + SMALL, seen));
    }
    return files.length ? { files, images } : {};
  }
  const api = {
    list: use => follow(async () =>                   // calls use([{id, title, time, running, background, error, unseen, open, side}, ...]) now, and at each change
      (await call("")).map(c => ({ ...c, open: c.id === open(), side: sideOf(c.id) })), use),        // side: the chat that a side chat belongs to
    find: words => call("?find=" + encodeURIComponent(words)),        // [{id, text, time, in}]: the chats where that was said, a piece of it, the time of that message, and the chat or side chat it is in
    seen: chat => call(`/${chat}/seen`, {}),          // the user looks at it, so it is not unseen any more
    follow: (use, other) => {                         // the same for the open chat: {id, messages, waiting, running, background, error, connect, problems, stats}
      let chat = none, draft = null, seen = false, turn = 0;        // While the agent writes a message, there is a draft too: {thinking, text}, so far
      const show = () => use(chat.running && draft?.at === chat.messages.length ? { ...chat, draft } : chat);
      const listen = async id => {                    // asks what is new, and gets the answer when there is something
        const mine = ++turn, on = () => mine === turn && seen && chat.id === id && chat.running;
        for (let mark = 0; on();) {
          const now = await call(`/${id}/draft?after=${mark}`).catch(() => null);
          if (!on()) break;
          if (now?.running && now.mark === mark) continue;
          if (now?.draft) draft = now.draft;
          if (now?.running && draft?.at === chat.messages.length && now.draft) show(); else await look();
          if (now?.running) mark = now.mark; else if (on()) await new Promise(use => setTimeout(use, 1000));
        }
        if (mine === turn) { turn++; listening = ""; }
      };
      let listening = "";                             // the chat that is listened to
      const start = () => { if (seen && chat.running && listening !== chat.id) listen(listening = chat.id); };
      const look = follow(async () => {
        const id = other ? other() : open();          // with other, a function that gives a chat's id, it follows that chat. It gives back a function that reads again now.
        return id ? { id, ...await call("/" + id) } : id === null ? undefined : none;
      }, now => { if (now.id !== chat.id) draft = null; chat = now; show(); start(); });
      novum.seen(yes => { seen = yes; start(); });    // a browser has only a few requests at a time, so a view that nobody sees does not hold one
      return look;
    },
    send: async (text, chat = open(), files = [], side, quote) => {       // sends the agent a message from the user, in the open chat, in "new" or in a chat's id. files are File objects.
      const id = chat && chat !== "new" ? chat        // With side, the id of a side chat, the agent is told what came out of that. Then the text can be empty
      // quote: {words, time, said}, words of that chat that it is about, the time of a message near them, and if the agent said them
        : new Date().toISOString().slice(0, 19).replace(/\D/g, "") + "-" + Math.random().toString(36).slice(2, 6);
      await call("/" + id, { text, side, quote, ...await upload(id, files) });
      if (id !== chat) api.open(id); else again();
    },
    side: async (text, chat = open(), files = [], about = {}) => {       // asks something apart from a chat: starts a side chat, which knows all that is in it now, and gives its id.
      const id = `${chat}_side_${Date.now().toString(36)}`;       // Its messages after the one with "side" are its own. The chat it came from does not change.
      await call("/" + id, { text, from: chat, about, ...await upload(id, files) });       // about: {words, time}, the words it is about, and the time of a message near them
      again();
      return id;
    },
    sides: use => follow(async () => {                // the side chats of the open chat: calls use([{id, running, words, about, at, talk: [{asked, answer}, ...]}, ...]) now, and at each change
      const id = open();                              // about: the time of a message near the words. at: how many messages the chat had when it was asked
      return id ? call(`/${id}/sides`) : [];
    }, use),
    picture: (message, number, chat = open()) =>      // the address of a picture: which message in the chat, and which of its images
      novum.address(`chats/${chat}/pictures/${message}/${number}`),
    shown: (message, number, chat = open()) =>        // the same for a picture in what the agent said: which of the "shows" of that message
      novum.address(`chats/${chat}/shows/${message}/${number}`),
    view: async view =>                               // opens a view, such as Shopping/main or Shopping/main#bread. false if it is not there any more
      (await novum.api("views/" + view.split("#")[0].split("/").map(encodeURIComponent).join("/"))).there && novum.show(view),
    files: message =>                                 // the paths of what the user sent with a message that is not one of its pictures
      (message.files ?? []).filter(f => ![f, f + SMALL].some(p => message.images?.includes(p))),
    back: async (time, chat = open()) => {            // takes back a message that waits, by its time. An error if the agent has read it
      try { await call(`/${chat}/back`, { time }); } finally { again(); }
    },
    stop: async (chat = open()) => void await call(`/${chat}/stop`, {}),      // stops the agent in that chat, and what it runs in the background
    again: async (chat = open()) => { await call(`/${chat}/again`, {}); again(); },       // goes on after an error
    rename: async (chat, title) => { await call(`/${chat}/title`, { title }); again(); },       // without a title, it is called after its first words again
    delete: async chat => {                           // for good, with its side chats
      await call(`/${chat}/delete`, {});
      novum.notify("Chat/deleted", chat); again();
    },
    model: use => follow(async () => {                // what answers in the open chat: {provider, model, effort, providers}. Without a model, none was picked yet
      const id = open();
      return novum.api(id ? `chats/${id}/model` : "model");
    }, use),
    providers: () => novum.api("providers"),            // [{id, name, ready}]: what the user calls each, and if it is connected. The view Providers/main lets the user connect one
    models: provider => novum.api("model/" + encodeURIComponent(provider)),       // {models, problem}: the names of its models, or why it cannot list them. The first line of that is for the user
    about: (provider, model) => novum.api(`model/${encodeURIComponent(provider)}?about=${encodeURIComponent(model)}`),       // {limit, sees, efforts}: the most tokens it takes, or 0 if that is not known, if it sees pictures, or null, and how much it can be asked to think, such as ["low", "high"]
    pick: async (provider, model, chat = open(), effort = "") => {        // another one answers in that chat from the next step, and in new ones. Without an effort, it thinks as much as it does by itself
      await novum.api(chat ? `chats/${chat}/model` : "model", { provider, model, effort }); again();
    },
    open: (chat, place) => {                          // shows a chat. "" is a new, empty one. With a place, {in, time, words}, it goes to that message and shows where the words are
      const to = place ? [place.in, place.time, encodeURIComponent(place.words)].join("/") : chat;
      if (HERE) location.replace("#" + to); else novum.show("Chat/chat#" + to);
    },
    place: () => { const now = link(); return now.time || now.id !== now.chat ? now : null; },       // for Chat/chat: where in the open chat to go, as {id, chat, time, words}, or null. id is the chat or the side chat
    arrived: () => location.replace("#" + open()),    // it went there
  };
  return api;
})();
