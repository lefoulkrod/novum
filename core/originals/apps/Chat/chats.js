// The chats, for a view: <script src="/novum.js"></script><script src="/apps/Chat/chats.js"></script>. It uses only novum.js and the API of Chat.
const chats = (() => {
  const OPEN = "Chat/open";                           // what the views share: the chat the user has open. "" is a new one
  let own = location.hash.slice(1) || null;           // the same for a view that is opened by itself
  let begun;                                          // what is open before the user opened any: the chat that novum began in recovery mode, or a new one
  const open = () => { const id = novum.alone ? own : novum.shared(OPEN); return id === null && !novum.alone ? begun : id; };      // undefined is not known yet
  const call = (path, value) => novum.api("chats" + path, value, "Chat");
  const all = async () => { const list = await call(""); begun ??= list.some(c => c.id === "Recovery") ? "Recovery" : ""; return list; };
  const sideOf = id => id.match(/^(.+)_side_\w+$/)?.[1];      // the chat that a side chat was asked in
  const none = { id: "", messages: [], waiting: [], running: false, error: null, problems: {}, stats: {} };
  const looks = [], again = () => looks.forEach(look => look());
  const follow = (read, use) => { const look = novum.follow(read, use); looks.push(look); return look; };
  const api = {
    list: use => follow(async () =>                   // calls use([{id, title, running, open, side}, ...]) now, and at each change
      (await all()).map(c => ({ ...c, open: c.id === open(), side: sideOf(c.id) })), use),        // side: the chat that a side chat belongs to
    follow: (use, other) => follow(async () => {      // the same for the open chat: {id, messages, waiting, running, error, problems, stats}
      if (novum.alone) own ??= (await call("")).find(c => !sideOf(c.id))?.id ?? "";
      if (begun === undefined) await all();
      const id = other ? other() : open();            // with other, a function that gives a chat's id, it follows that chat. It gives back a function that reads again now.
      return id ? { id, ...await call("/" + id) } : id === "" ? none : undefined;
    }, use),
    send: async (text, chat = open()) => {            // sends the agent a message from the user, in the open chat, in "new" or in a chat's id
      const id = chat && chat !== "new" ? chat
        : new Date().toISOString().slice(0, 19).replace(/\D/g, "") + "-" + Math.random().toString(36).slice(2, 6);
      await call("/" + id, { text });
      if (id !== chat) api.open(id); else again();
    },
    side: async (text, chat = open()) => {            // asks something apart from a chat: starts a side chat, a copy of it that goes its own way, and gives its id.
      const id = `${chat}_side_${Date.now().toString(36)}`;       // Its messages after the one with "side" are its own. The chat it came from does not change.
      await call("/" + id, { text, from: chat });
      again();
      return id;
    },
    picture: (message, number, chat = open()) =>      // the address of a picture: which message in the chat, and which of its images
      novum.address(`chats/${chat}/pictures/${message}/${number}`, "Chat"),
    stop: async (chat = open()) => void await call(`/${chat}/stop`, {}),      // stops the agent in that chat
    model: use => follow(() => novum.api("model", undefined, "Chat"), use),     // what answers in every chat: {tool, model, tools}. tools are the model tools there are
    models: tool => novum.api("model/" + encodeURIComponent(tool), undefined, "Chat"),       // {models, problem}: the names of its models, or why it cannot list them
    pick: async (tool, model) => { await novum.api("model", { tool, model }, "Chat"); again(); },       // another one answers from the next step
    open: chat => {                                   // shows a chat. "" is a new, empty one
      if (novum.alone) { own = chat; again(); return; }
      novum.share(OPEN, chat);
      if (novum.view !== "Chat/chat") novum.show("Chat/chat");
    },
  };
  return api;
})();
