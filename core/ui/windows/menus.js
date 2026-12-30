// ---- menus ----

import { popup, save, state } from "./common.js";
import { float } from "./drag.js";
import { drawn } from "./place.js";
import { close, collapse, drop, fill, full, grid, homeOf, kids, label, leaves, minimize, openTab, parentOf, part, ready, setPlace, shown, size, thin, tile, was } from "./tree.js";
import { go } from "./views.js";

export function choose(x, y, n, name, from) {                // what can be done with a view, or with all the tabs of a group if no view is given: the same as by dragging
  const names = name ? [name] : shown(n), open = name || openTab(n), docked = !state.layout.windows.includes(n);
  const rest = shown(n).filter(t => !names.includes(t)), lone = docked && !leaves(state.layout.docked).some(k => shown(k).some(t => !names.includes(t)));      // nothing to dock it beside
  const to = side => () => { drop({ side }, names, open); save(true); };
  const snap = where => () => { setPlace(n, part(where)); save(true); };
  const places = full() ? [["back", "Show all windows", () => fill(null), null, "↓"]] : [
    ["fill", "Fill the page", () => fill(open)],
    docked && ["float", "Float as a window", () => { const g = drawn.groups.find(g => g.n === n); float(names, { ...g, x: g.x + 24, y: g.y + 24 }, open); }, null, "F"],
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
export function chooseBar(e, b) {                            // the line between two docked parts
  const up = parentOf(b.a), all = kids(up), list = shown(up);
  e.preventDefault();
  popup(e.clientX, e.clientY, [
    ["even", "Make both the same size", () => { b.a.size = b.b.size = (size(b.a) + size(b.b)) / 2; save(true); }],
    list.length > 2 && ["even", `Make all ${list.length} the same size`, () => { for (const k of list) k.size = 1; save(true); }],
    ["swap", b.row ? "Swap left and right" : "Swap top and bottom", () => { const i = all.indexOf(b.a), j = all.indexOf(b.b); [all[i], all[j]] = [all[j], all[i]]; save(true); }],
  ]);
}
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
