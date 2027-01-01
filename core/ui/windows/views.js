// ---- views in iframes, and loading them again when their files change ----

import { el, redraw, stage, state } from "./common.js";
import { join, ready, show } from "./tree.js";

// The agent can change every view, so they come from another port: to a browser that is another website, which cannot touch this page. Those the agent
// made come from another name for this computer too, so that the browser gives them a process of their own. One that hangs cannot hang this page or Chat.
const host = { localhost: "127.0.0.1", "127.0.0.1": "localhost" }[location.hostname] || location.hostname;
const viewsAt = v => `${location.protocol}//${v.built_in ? location.hostname : host}:${+location.port + 9}`;     // 4109, if this is 4100
export const frames = new Map();                            // the iframe of each view
let links = {};         // what is after the # in the address of each view, which says what it shows. Kept for when the view or the page loads again
try { links = { ...JSON.parse(sessionStorage.links) }; } catch { /* nothing was kept */ }
let tokens = "";        // what the look and style.css set, which the views get too
const seen = {};        // versions of views that were seen once, and are loaded when they are seen again

function load(v) {
  const f = el("iframe", "", { title: v.title });
  f.dataset.name = v.name;
  f.version = v.changed;
  f.at = `${viewsAt(v)}/apps/${encodeURIComponent(v.app)}/${v.page.split("/").map(encodeURIComponent).join("/")}`;
  let tries = 0;
  f.addEventListener("load", () => {
    if (f.contentWindow) tell(f);     // novum.js also asks, but a view may do without it
    if (v.built_in) setTimeout(() => { if (!f.said && f.isConnected && tries++ < 5) f.src = `${f.at}?${tries}${links[v.name] ?? ""}`; }, 2000);       // those of novum use it, so it did not load
  });
  f.sandbox = "allow-scripts allow-forms allow-modals allow-downloads allow-popups allow-popups-to-escape-sandbox allow-same-origin";
  f.allow = "clipboard-write";        // so that a button in a view can copy
  f.src = f.at + (links[v.name] ?? "");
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
      f.next = null; frames.set(name, next); f.remove(); redraw();
    };
    next.onload = swap; setTimeout(swap, 4000);
    stage.append(next);
  }
  return soon;
}
export const tell = (f, more) => f.contentWindow?.postMessage({ novum: 1, tokens, open: f.open, ...more }, "*");      // open: if it is on the page now, and not in a tab behind another one
const all = () => stage.querySelectorAll("iframe");
export function restyle(now) { tokens = now; for (const f of all()) tell(f); }
export function notify(from, name, value) { for (const f of all()) if (f !== from) tell(f, { notify: name, value }); }
export function keep(name, link) {
  links[name] = link;
  try { sessionStorage.links = JSON.stringify(links); } catch { /* it is only lost when the page loads again */ }
}
export function follow(to) {                          // to is a view, such as Garden/plant#quince. Gives it the link, and gives back its name
  const name = state.views.find(v => to.startsWith(v.name + "#"))?.name;
  if (!name) return to;
  keep(name, to.slice(name.length));
  const f = frames.get(name);
  for (const one of [f, f?.next]) one?.contentWindow?.location.replace(one.at + links[name]);      // it does not load again, because only what is after the # is different
  return name;
}
export function go(name, mate) {                      // to a view, opened if it was not, or as a tab beside mate
  state.front = state.current = state.found = name;
  if (mate) join(name, mate); else show(name);
  setTimeout(() => { if (state.current === name) frames.get(name)?.focus(); }, 320);       // when it is drawn, so that typing goes there
  setTimeout(() => { if (state.found === name) state.found = null; }, 1000);
}
