// ---- what the user does with keys and clicks, also inside the views, and what the views ask for ----

import { closeMenu, mac, menu, popup, redraw, save, stage, state } from "./common.js";
import { commandCenter, launch } from "./command-center.js";
import { drag, float, stopDrag } from "./drag.js";
import { openLooks } from "./looks.js";
import { arrangements } from "./menus.js";
import { drawn } from "./place.js";
import { enter, wanted } from "./spaces.js";
import { close, drop, fill, full, has, homeOf, leaves, minimize, others, part, raise, ready, setPlace, show, shown, tile } from "./tree.js";
import { follow, go, keep, notify, tell } from "./views.js";

// The keys, with Alt and Shift held, or Control and Option on a Mac. They are for the view that the user is in. novum.js passes them on from inside a view.
// Control and K, or Command and K on a Mac, is the command center.
const KEYS = /^(Arrow(Left|Right|Up|Down)|Key[WFT]|Digit[1-9])$/;
const chord = e => (mac ? e.ctrlKey && e.altKey : e.altKey && e.shiftKey) && !e.metaKey;
function key(code) {
  if (!state.layout || state.small) return;
  if (code.startsWith("Digit")) return enter(state.page.spaces[code[5] - 1]);
  if (code === "KeyT") return tile();
  if (full()) {
    if (code === "ArrowUp") return;
    if (code === "ArrowDown") return fill(null);
    state.current = full();
    if (code === "KeyW") return close(full());
    delete state.layout.fill; save();                 // the others are for where it is among the windows
  }
  const n = state.current && homeOf(state.current), g = n && drawn.groups.find(g => g.n === n);
  if (!g) return;
  const W = stage.clientWidth, side = { ArrowLeft: "left", ArrowRight: "right" }[code], others = leaves(state.layout.docked).some(k => shown(k).some(t => t !== state.current));
  const at = g.window && Math.abs(g.w - (W - state.gap) / 2) < 3 && (g.x < 3 ? "left" : g.x + g.w > W - 3 ? "right" : null);     // the half of the page that a window is on
  const put = to => { if (typeof to === "string") setPlace(n, part(to)); else drop(to, [state.current], state.current); save(true); };
  if (code === "KeyW") close(state.current);
  else if (code === "KeyF") g.window ? put({ side: "right" }) : float([state.current], { ...g, x: g.x + 24, y: g.y + 24 }, state.current);
  else if (side) { if (g.window) put(side); else if (others) put({ side }); }                    // a window takes that half, a docked view goes to that side
  else if (code === "ArrowUp") { if (at) put("top " + at); else fill(state.current); }      // up from a half is its top corner, else it fills the page
  else if (at) put("bottom " + at);                                                              // down: back from that, the bottom corner, or minimized
  else if (g.window) minimize(n);
}
addEventListener("contextmenu", e => {                // on the page itself, where no view is
  if (!state.layout || state.small || e.target.closest(".group, .bar, #menu, button")) return;
  e.preventDefault();
  popup(e.clientX, e.clientY, arrangements());
});
addEventListener("keydown", e => {
  if ((mac ? e.metaKey : e.ctrlKey) && !e.altKey && !e.shiftKey && e.code === "KeyK") { e.preventDefault(); launch(); return; }
  if (commandCenter.open) return;
  if (chord(e) && KEYS.test(e.code)) { e.preventDefault(); state.current = document.activeElement?.dataset?.key || state.current; key(e.code); return; }
  if (e.key !== "Escape") return;
  if (drag) stopDrag(false); else if (!menu.hidden) closeMenu(); else if (full()) fill(null);
});

addEventListener("message", e => {
  const f = [...stage.querySelectorAll("iframe")].find(f => f.contentWindow === e.source);
  if (!f || e.data?.novum !== 1) return;
  f.said = true;
  if (typeof e.data.notify === "string") notify(f, e.data.notify, e.data.value);
  else if (typeof e.data.link === "string") keep(f.dataset.name, e.data.link);
  else if (e.data.close) {
    if (state.layout.fill === f.dataset.name) delete state.layout.fill;       // the windows come back, and not the tab beside it
    close(f.dataset.name);
    if (typeof e.data.show === "string") go(follow(e.data.show));
  }
  else if (typeof e.data.show === "string") {
    const name = follow(e.data.show), whole = e.data.fill, asks = f.dataset.name;
    if (homeOf(asks) || homeOf(name)) { state.front = name; show(name); if (whole && ready(name)) fill(name); }
    else { wanted.add(others().some(s => has(s, name)) ? name : asks); redraw(); }      // it is in another space: that gets a dot, and the user stays where they are
  }
  else if (e.data.looks) openLooks();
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
  if (n && !drag) { if (raise(n)) save(); else redraw(); }
}, 150);
