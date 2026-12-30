// ---- views in iframes, and loading them again when their files change ----

import { closeMenu, el, stage, state } from "./common.js";
import { drag } from "./drag.js";
import { draw } from "./draw.js";
import { launch } from "./command-center.js";
import { KEYS, key } from "./menus.js";
import { openSetup } from "./setup.js";
import { save, tokens } from "./sync.js";
import { has, homeOf, others, raise, ready, show, wanted } from "./tree.js";

// The agent can change every view, so they come from another port: to a browser that is another website, which cannot touch this page. Those the agent
// made come from another name for this computer too, so that the browser gives them a process of their own. One that hangs cannot hang this page or Chat.
const host = { localhost: "127.0.0.1", "127.0.0.1": "localhost" }[location.hostname] || location.hostname;
const viewsAt = v => `${location.protocol}//${v.built_in ? location.hostname : host}:${+location.port + 9}`;     // 4109, if this is 4100
export const frames = new Map();                            // the iframe of each view
let shared = {};         // what the views tell each other. The page only passes it on, and keeps it for when it loads again
try { shared = JSON.parse(sessionStorage.shared); } catch { /* nothing was kept */ }
export const forget = () => { shared = {}; delete sessionStorage.shared; };        // it is of another novum, which was at this address before
const seen = {};        // versions of views that were seen once, and are loaded when they are seen again

function load(v) {
  const f = el("iframe", "", { title: v.title });
  f.dataset.name = v.name;
  f.version = v.changed;
  const from = `${viewsAt(v)}/apps/${encodeURIComponent(v.app)}/${v.page.split("/").map(encodeURIComponent).join("/")}`;
  let tries = 0;
  f.addEventListener("load", () => {
    if (f.contentWindow) tell(f);     // novum.js also asks, but a view may do without it
    if (v.built_in) setTimeout(() => { if (!f.said && f.isConnected && tries++ < 5) f.src = from; }, 2000);       // those of novum use it, so it did not load
  });
  f.sandbox = "allow-scripts allow-forms allow-modals allow-downloads allow-popups allow-popups-to-escape-sandbox allow-same-origin";
  f.allow = "clipboard-write";        // so that a button in a view can copy
  f.src = from;
  return f;
}
export function frameFor(name) {
  if (!frames.has(name)) { const f = load(ready(name)); frames.set(name, f); stage.append(f); }
  return frames.get(name);
}
export function reload() {                                  // true if it has to look again soon
  let soon = false;
  for (const [name, f] of frames) {
    const v = ready(name), now = v?.changed;
    if (!v || now === (f.next || f).version) { delete seen[name]; continue; }
    if (seen[name] !== now) { seen[name] = now; soon = true; continue; }     // wait until the agent is done writing
    // Load the new one behind the old one, so that nothing flashes.
    f.next?.remove();
    const next = f.next = load(v);
    next.open = f.open;
    next.style.cssText = f.style.cssText;
    next.style.visibility = "hidden"; next.style.viewTransitionName = "";
    const swap = () => {
      if (f.next !== next || frames.get(name) !== f) return;
      f.next = null; frames.set(name, next); f.remove(); draw();
    };
    next.onload = swap; setTimeout(swap, 4000);
    stage.append(next);
  }
  return soon;
}
export const tell = (f, more) => f.contentWindow?.postMessage({ novum: 1, shared, tokens, open: f.open, ...more }, "*");      // open: if it is on the page now, and not in a tab behind another one
addEventListener("message", e => {
  const f = [...stage.querySelectorAll("iframe")].find(f => f.contentWindow === e.source);
  if (!f || e.data?.novum !== 1) return;
  f.said = true;
  if (typeof e.data.share === "string") {
    shared = { ...shared, [e.data.share]: e.data.value };
    try { sessionStorage.shared = JSON.stringify(shared); } catch { /* it is only lost when the page loads again */ }
    stage.querySelectorAll("iframe").forEach(f => tell(f));
  }
  else if (typeof e.data.show === "string") {
    const { show: name } = e.data, asks = f.dataset.name;
    if (homeOf(asks) || homeOf(name)) { state.front = name; show(name); }
    else { wanted.add(others().some(s => has(s, name)) ? name : asks); draw(); }      // it is in another space: that gets a dot, and the user stays where they are
  }
  else if (e.data.setup) openSetup();
  else if (e.data.key === "KeyK") launch();
  else if (KEYS.test(e.data.key)) { state.current = f.dataset.name; key(e.data.key); }
  else tell(f);
});


// A click inside a view is not seen here, but the browser says which iframe has the focus.
let last = null;
setInterval(() => {
  const name = document.activeElement?.tagName === "IFRAME" ? document.activeElement.dataset.name : null;
  if (name === last) return;
  last = name;
  if (!name || !state.layout) return;
  closeMenu();
  state.current = name;
  const n = homeOf(name);
  if (n && !drag) { if (raise(n)) save(); else draw(); }
}, 150);
