// ---- views in iframes, and loading them again when their files change ----

// The agent can change every view, so they come from another port: to a browser that is another website, which cannot touch this page. Those the agent
// made come from another name for this computer too, so that the browser gives them a process of their own. One that hangs cannot hang this page or Chat.
const host = { localhost: "127.0.0.1", "127.0.0.1": "localhost" }[location.hostname] || location.hostname;
const viewsAt = v => recovering ? "" : `${location.protocol}//${v.own ? location.hostname : host}:${+location.port + 9}`;     // 4109, if this is 4100. In recovery mode only the originals run
let shared = {};         // what the views tell each other. The page only passes it on, and keeps it for when it loads again
const recall = () => { try { shared = JSON.parse(sessionStorage[recovering ? "recovery" : "shared"]); } catch { shared = {}; } };      // recovery mode has chats of its own
let seen = {};          // versions of views that were seen once, and are loaded when they are seen again
recall();

function load(v) {
  // An address of this page itself would let a view change the page.
  const apart = v.url && new URL(v.url).origin === location.origin;
  const f = el("iframe", "", { title: v.title });
  f.dataset.name = v.name;
  f.version = v.url + " " + v.changed;
  f.addEventListener("load", () => f.contentWindow && tell(f));     // novum.js also asks, but a view may do without it
  if (!recovering) f.sandbox = "allow-scripts allow-forms allow-modals allow-downloads allow-popups allow-popups-to-escape-sandbox" + (apart ? "" : " allow-same-origin");
  if (v.url) whenUp(v.url, f); else f.src = `${viewsAt(v)}/apps/${encodeURIComponent(v.app)}/${v.page.split("/").map(encodeURIComponent).join("/")}`;
  return f;
}
async function whenUp(url, f) {                       // the app behind an address can start later than the page
  for (let i = 0; !i || f.isConnected; i++) {
    if (await fetch(url, { mode: "no-cors" }).then(() => true, () => false)) break;
    await new Promise(r => setTimeout(r, 1000));
  }
  f.src = url;
}
function frameFor(name) {
  if (!frames.has(name)) { const f = load(ready(name)); frames.set(name, f); stage.append(f); }
  return frames.get(name);
}
function reload() {
  for (const [name, f] of frames) {
    const v = ready(name), now = v && v.url + " " + v.changed;
    if (!v || now === (f.next || f).version) { delete seen[name]; continue; }
    if (seen[name] !== now) { seen[name] = now; continue; }     // wait until the agent is done writing
    // Load the new one behind the old one, so that nothing flashes.
    f.next?.remove();
    const next = f.next = load(v);
    next.style.cssText = f.style.cssText;
    next.style.visibility = "hidden"; next.style.viewTransitionName = "";
    const swap = () => {
      if (f.next !== next || frames.get(name) !== f) return;
      f.next = null; frames.set(name, next); f.remove(); draw();
    };
    next.onload = swap; setTimeout(swap, 4000);
    stage.append(next);
  }
}
const tell = f => ready(f.dataset.name)?.url || f.contentWindow.postMessage({ novum: 1, shared, tokens }, "*");     // not to outside websites
addEventListener("message", e => {
  const f = [...stage.querySelectorAll("iframe")].find(f => f.contentWindow === e.source);
  if (!f || e.data?.novum !== 1 || ready(f.dataset.name)?.url) return;      // not from outside websites
  if (typeof e.data.share === "string") {
    shared = { ...shared, [e.data.share]: e.data.value };
    try { sessionStorage[recovering ? "recovery" : "shared"] = JSON.stringify(shared); } catch { /* it is only lost when the page loads again */ }
    stage.querySelectorAll("iframe").forEach(tell);
  }
  else if (typeof e.data.show === "string") { front = e.data.show; show(e.data.show); }
  else if (e.data.key === "KeyK") launch();
  else if (KEYS.test(e.data.key)) { current = f.dataset.name; key(e.data.key); }
  else tell(f);
});


// A click inside a view is not seen here, but the browser says which iframe has the focus.
let last = null;
setInterval(() => {
  const name = document.activeElement?.tagName === "IFRAME" ? document.activeElement.dataset.name : null;
  if (name === last) return;
  last = name;
  if (!name || !layout) return;
  closeMenu();
  current = name;
  const n = homeOf(name);
  if (n && !drag) { if (raise(n)) save(); else draw(); }
}, 150);
