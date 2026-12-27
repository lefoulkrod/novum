// For views: <script src="/novum.js"></script>
const novum = (() => {
  const at = file => location.pathname.split("/").slice(0, 2).join("/") + "/" + encodeURIComponent(file);
  const check = r => { if (!r.ok) throw Error(`novum: ${r.url} gave ${r.status}`); return r; };
  const load = async file => {                        // null if there is no such file
    const r = await fetch(at(file));
    return r.status === 404 ? null : check(r).json();
  };
  const save = async (file, value) => void check(await fetch(at(file), {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(value ?? null) }));
  function watch(file, use) {                         // use(value) now, and each time the file changes
    let last;
    (async function look() {
      try {
        const value = await load(file), text = JSON.stringify(value);
        if (text !== last) { last = text; use(value); }
      } catch (e) { console.error(e); }
      setTimeout(look, 1000);
    })();
  }
  let count = 0;
  const send = (text, chat) => new Promise((ok, no) => {      // to the open chat, or a new one if chat is "new"
    if (parent === window) return no(Error("novum.send only works in a tab of the chat page"));
    const mine = ++count;
    addEventListener("message", function answer(e) {
      if (e.source !== parent || e.data?.novum !== mine) return;
      removeEventListener("message", answer);
      e.data.ok ? ok() : no(Error("novum: the message was not sent"));
    });
    parent.postMessage({ novum: mine, text, chat }, "*");
  });
  return { load, save, watch, send };
})();
