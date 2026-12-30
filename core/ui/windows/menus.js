// ---- menus and keys ----

import { closeMenu, mac, menu, popup, stage, state } from "./common.js";
import { drag, float, stopDrag } from "./drag.js";
import { GAP, close, groups, small } from "./draw.js";
import { commandCenter, go, launch, name as askName } from "./command-center.js";
import { offer, save } from "./sync.js";
import { add, collapse, drop, enter, fill, full, grid, homeOf, kids, label, leaves, minimize, openTab, parentOf, pin, part, ready, remove, rename, setPlace, shown, size, thin, tile, was } from "./tree.js";

export function choose(x, y, n, name, from) {                // what can be done with a view, or with all the tabs of a group if no view is given: the same as by dragging
  const names = name ? [name] : shown(n), open = name || openTab(n), docked = !state.layout.windows.includes(n);
  const rest = shown(n).filter(t => !names.includes(t)), lone = docked && !leaves(state.layout.docked).some(k => shown(k).some(t => !names.includes(t)));      // nothing to dock it beside
  const to = side => () => { drop({ side }, names, open); save(true); };
  const snap = where => () => { setPlace(n, part(where)); save(true); };
  const places = full() ? [["back", "Show all windows", () => fill(null), null, "↓"]] : [
    ["fill", "Fill the page", () => fill(open)],
    docked && ["float", "Float as a window", () => { const g = groups.find(g => g.n === n); float(names, { ...g, x: g.x + 24, y: g.y + 24 }, open); }, null, "F"],
    ...docked ? [] : [["minimize", "Minimize", () => minimize(n)], ["snap-left", "Snap to the left half", snap("left"), null, "←"], ["snap-right", "Snap to the right half", snap("right"), null, "→"]],
    ...lone ? [] : [["dock-left", "Dock on the left", to("left"), null, docked && "←"], ["dock-right", "Dock on the right", to("right"), null, docked ? "→" : "F"], ["dock-top", "Dock at the top", to("top")], ["dock-bottom", "Dock at the bottom", to("bottom")]],
  ];
  popup(x, y, [
    ...places,
    null,
    ["close", names.length > 1 ? `Close all ${names.length} tabs` : "Close", () => close(...names), null, names.length === 1 && "W"],
    rest.length > 0 && ["close", "Close the other tabs", () => close(...rest)],
  ], from);
}
// The keys, with Alt and Shift held, or Control and Option on a Mac. They are for the view that the user is in. novum.js passes them on from inside a view.
// Control and K, or Command and K on a Mac, is the command center.
export const KEYS = /^(Arrow(Left|Right|Up|Down)|Key[WFT]|Digit[1-9])$/;
const chord = e => (mac ? e.ctrlKey && e.altKey : e.altKey && e.shiftKey) && !e.metaKey;
export function key(code) {
  if (!state.layout || small) return;
  if (code.startsWith("Digit")) return enter(state.page.spaces[code[5] - 1]);
  if (code === "KeyT") return tile();
  if (full()) {
    if (code === "ArrowUp") return;
    if (code === "ArrowDown") return fill(null);
    state.current = full();
    if (code === "KeyW") return close(full());
    delete state.layout.fill; save();                 // the others are for where it is among the windows
  }
  const n = state.current && homeOf(state.current), g = n && groups.find(g => g.n === n);
  if (!g) return;
  const W = stage.clientWidth, side = { ArrowLeft: "left", ArrowRight: "right" }[code], others = leaves(state.layout.docked).some(k => shown(k).some(t => t !== state.current));
  const at = g.window && Math.abs(g.w - (W - GAP) / 2) < 3 && (g.x < 3 ? "left" : g.x + g.w > W - 3 ? "right" : null);     // the half of the page that a window is on
  const put = to => { if (typeof to === "string") setPlace(n, part(to)); else drop(to, [state.current], state.current); save(true); };
  if (code === "KeyW") close(state.current);
  else if (code === "KeyF") g.window ? put({ side: "right" }) : float([state.current], { ...g, x: g.x + 24, y: g.y + 24 }, state.current);
  else if (side) { if (g.window) put(side); else if (others) put({ side }); }                    // a window takes that half, a docked view goes to that side
  else if (code === "ArrowUp") { if (at) put("top " + at); else fill(state.current); }      // up from a half is its top corner, else it fills the page
  else if (at) put("bottom " + at);                                                              // down: back from that, the bottom corner, or minimized
  else if (g.window) minimize(n);
}
export function chooseBar(e, b) {                            // the line between two docked parts
  const up = parentOf(b.a), all = kids(up), list = shown(up);
  e.preventDefault();
  popup(e.clientX, e.clientY, [
    ["even", "Make both the same size", () => { b.a.size = b.b.size = (size(b.a) + size(b.b)) / 2; save(true); }],
    list.length > 2 && ["even", `Make all ${list.length} the same size`, () => { for (const k of list) k.size = 1; save(true); }],
    ["swap", b.row ? "Swap left and right" : "Swap top and bottom", () => { const i = all.indexOf(b.a), j = all.indexOf(b.b); [all[i], all[j]] = [all[j], all[i]]; save(true); }],
  ]);
}
export function spaceActions(s) {
  return [
    ["plus", "New space", () => askName("Name the new space", "", add)],
    ...state.page.spaces.length < 2 ? [] : [["pin", s.pinned ? `Unpin ${s.name}` : `Pin ${s.name} to the bar on top`, () => pin(s)], ["pen", `Rename ${s.name}`, () => askName(`Rename ${s.name}`, s.name, name => rename(s, name))], ["close", `Remove ${s.name}`, () => offer(`Undo: remove ${s.name}`, remove(s))]],
  ];
}
export function chooseSpace(from, s) { const r = from.getBoundingClientRect(); popup(r.left, r.bottom + 4, spaceActions(s).slice(1), from); }
export function arrangements() {                             // for the whole page
  const last = [...was.keys()].findLast(name => ready(name) && !homeOf(name));
  return [
    !!full() && ["back", "Show all windows", () => fill(null), null, "↓"],
    !!last && ["reset", `Open ${label(last)} again`, () => go(last)],
    ["grid", "Arrange in a grid", grid],
    ["header", thin() ? "Show the whole bar on top" : "Collapse the bar on top", collapse],
    ["tile", "Tile the windows", tile, { disabled: state.layout.windows.filter(n => shown(n).length && !n.minimized).length < 2 }, "T"],
  ];
}
addEventListener("contextmenu", e => {                // on the page itself, where no view is
  if (!state.layout || small || e.target.closest(".group, .bar, #menu, button")) return;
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
