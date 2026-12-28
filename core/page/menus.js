// ---- menus and keys ----

function choose(x, y, n, name, from) {                // what can be done with a view, or with all the tabs of a group if no view is given: the same as by dragging
  const names = name ? [name] : shown(n), open = name || openTab(n), docked = !layout.windows.includes(n), filled = names.includes(big);
  const rest = shown(n).filter(t => !names.includes(t)), lone = docked && !leaves(layout.docked).some(k => shown(k).some(t => !names.includes(t)));      // nothing to dock it beside
  const to = side => () => { big = null; drop({ side }, names, open); save(true); };
  const snap = where => () => { big = null; setPlace(n, part(where)); save(true); };
  popup(x, y, [
    [filled ? "back" : "fill", filled ? "Back to its place" : "Fill the page", () => { big = filled ? null : open; morph(); }],
    docked && ["float", "Float as a window", () => { const g = groups.find(g => g.n === n); big = null; float(names, { ...g, x: g.x + 24, y: g.y + 24 }, open); }, null, "F"],
    ...docked ? [] : [["minimize", "Minimize", () => fold(n, true)], ["snap-left", "Snap to the left half", snap("left"), null, "←"], ["snap-right", "Snap to the right half", snap("right"), null, "→"]],
    ...lone ? [] : [["dock-left", "Dock on the left", to("left"), null, docked && "←"], ["dock-right", "Dock on the right", to("right"), null, docked ? "→" : "F"], ["dock-top", "Dock at the top", to("top")], ["dock-bottom", "Dock at the bottom", to("bottom")]],
    null,
    ["close", names.length > 1 ? `Close all ${names.length} tabs` : "Close", () => close(...names), null, names.length === 1 && "W"],
    rest.length > 0 && ["close", "Close the other tabs", () => close(...rest)],
  ], from);
}
// The keys, with Alt and Shift held, or Control and Option on a Mac. They are for the view that the user is in. novum.js passes them on from inside a view.
// Control and K, or Command and K on a Mac, is the launcher.
const KEYS = /^(Arrow(Left|Right|Up|Down)|Key[WFT])$/;
const chord = e => (mac ? e.ctrlKey && e.altKey : e.altKey && e.shiftKey) && !e.metaKey;
function key(code) {
  if (!layout || small) return;
  if (code === "KeyT") return tile();
  const n = current && homeOf(current), g = n && groups.find(g => g.n === n);
  if (!g) return;
  const W = stage.clientWidth, side = { ArrowLeft: "left", ArrowRight: "right" }[code], others = leaves(layout.docked).some(k => shown(k).some(t => t !== current));
  const at = g.window && !g.big && Math.abs(g.w - (W - GAP) / 2) < 3 && (g.x < 3 ? "left" : g.x + g.w > W - 3 ? "right" : null);     // the half of the page that a window is on
  const put = to => { big = null; if (typeof to === "string") setPlace(n, part(to)); else drop(to, [current], current); save(true); };
  if (code === "KeyW") close(current);
  else if (code === "KeyF") g.window ? put({ side: "right" }) : (big = null, float([current], { ...g, x: g.x + 24, y: g.y + 24 }, current));
  else if (side) { if (g.window) put(side); else if (others) put({ side }); }                    // a window takes that half, a docked view goes to that side
  else if (code === "ArrowUp") { if (at) put("top " + at); else { big = current; morph(); } }      // up from a half is its top corner, else it fills the page
  else if (g.big) { big = null; morph(); }                                                       // down: back from that, the bottom corner, or minimized
  else if (at) put("bottom " + at);
  else if (g.window) fold(n, true);
}
function chooseBar(e, b) {                            // the line between two docked parts
  const up = parentOf(b.a), all = kids(up), list = shown(up);
  e.preventDefault();
  popup(e.clientX, e.clientY, [
    ["even", "Make both the same size", () => { b.a.size = b.b.size = (size(b.a) + size(b.b)) / 2; save(true); }],
    list.length > 2 && ["even", `Make all ${list.length} the same size`, () => { for (const k of list) k.size = 1; save(true); }],
    ["swap", b.row ? "Swap left and right" : "Swap top and bottom", () => { const i = all.indexOf(b.a), j = all.indexOf(b.b); [all[i], all[j]] = [all[j], all[i]]; save(true); }],
  ]);
}
function arrangements() {                             // for the whole page
  const last = [...was.keys()].findLast(name => ready(name) && !homeOf(name));
  return [
    !!last && ["reset", `Open ${label(last)} again`, () => go(last)],
    ["grid", "Arrange in a grid", grid],
    ["tile", "Tile the windows", tile, { disabled: layout.windows.filter(n => shown(n).length && !n.minimized).length < 2 }, "T"],
  ];
}
addEventListener("contextmenu", e => {                // on the page itself, where no view is
  if (!layout || small || e.target.closest(".group, .bar, #menu, button")) return;
  e.preventDefault();
  popup(e.clientX, e.clientY, arrangements());
});
addEventListener("keydown", e => {
  if ((mac ? e.metaKey : e.ctrlKey) && !e.altKey && !e.shiftKey && e.code === "KeyK") { e.preventDefault(); launch(); return; }
  if (launcher.open) return;
  if (chord(e) && KEYS.test(e.code)) { e.preventDefault(); current = document.activeElement?.dataset?.key || current; key(e.code); return; }
  if (e.key !== "Escape") return;
  if (drag) stopDrag(false); else if (!menu.hidden) closeMenu(); else if (big) { big = null; morph(); }
});
