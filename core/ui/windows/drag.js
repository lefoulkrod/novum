// ---- dragging ----

import { $, el, redraw, save, stage, state } from "./common.js";
import { drawn, move, put } from "./place.js";
import { LEAST, arrange, drop, fill, full, label, leaves, oldPlace, openTab, part, pick, raise, setPlace, shown, size, take, tidy } from "./tree.js";

export let drag = null;        // what is being moved
const hint = $("#hint");
const NEAR = 8;         // pixels: a window that is moved this close to an edge lines up with it
const SPOT = 36;        // pixels: from one place to drop on to the next

function start(e, move, end) {
  if (e.button || drag) return null;
  stage.setPointerCapture(e.pointerId);     // the stage stays, while the thing that was pressed is drawn again
  return drag = { x: e.clientX, y: e.clientY, move, end, on: false };
}
stage.addEventListener("pointermove", e => {
  if (!drag) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (!drag.on && Math.hypot(dx, dy) < 5) return;
  if (!drag.on) { drag.on = true; document.body.classList.add("busy"); }
  const r = stage.getBoundingClientRect();
  drag.move(dx, dy, e.clientX - r.left, e.clientY - r.top, e);
});
export function stopDrag(good) {
  if (!drag) return;
  const d = drag;
  drag = null; point(null); mark([]); document.body.classList.remove("busy");
  if (d.on) { pressed = {}; d.end(good); }           // a press after a drag is not a double click
}
stage.addEventListener("pointerup", () => stopDrag(true));
stage.addEventListener("pointercancel", () => stopDrag(false));
let pressed = {};       // what was pressed last, and when. The same again soon after is a double click
function again(e, ...what) {
  const twice = e.timeStamp - pressed.at < 350 && what.every((w, i) => w === pressed.what[i]);
  pressed = twice ? {} : { what, at: e.timeStamp };
  return twice;
}

export function startBar(e, b) {                             // the line between two docked parts. A double click makes both the same size
  if (e.button) return;
  const a = size(b.a), z = size(b.b);
  if (again(e, b.a, b.b)) { b.a.size = b.b.size = (a + z) / 2; save(true); return; }
  start(e, (dx, dy) => { b.el.classList.add("on"); setBar(b, a, z, b.row ? dx : dy); },
    good => { if (good) save(); else { b.a.size = a; b.b.size = z; redraw(); } });
}
function setBar(b, a, z, by) {                               // moves the line by some pixels, from where the parts had the sizes a and z
  const least = Math.min(LEAST * b.each, (a + z) / 2);
  b.a.size = Math.min(a + z - least, Math.max(least, a + by * b.each));
  b.b.size = a + z - b.a.size;
  move();
}
let later;
export function moveBar(e, b) {                              // the same with the arrow keys
  const by = (b.row ? { ArrowLeft: -16, ArrowRight: 16 } : { ArrowUp: -16, ArrowDown: 16 })[e.key];
  if (!by || drag || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
  e.preventDefault();
  setBar(b, size(b.a), size(b.b), by);
  clearTimeout(later); later = setTimeout(save, 300);        // once, when the key is let go
}
export function startEdge(e, g, side) {                      // the edges and corners of a window
  const was = oldPlace(g.n), W = stage.clientWidth, H = stage.clientHeight, from = { x: g.x, y: g.y, w: g.w, h: g.h };
  if (raise(g.n)) redraw();
  start(e, (dx, dy) => {
    let { x, y, w, h } = from;
    if (side.includes("left")) { const right = x + w; x = Math.max(0, Math.min(right - 160, x + dx)); w = right - x; }
    if (side.includes("right")) w = Math.min(W - x, Math.max(160, w + dx));
    if (side.includes("top")) { const bottom = y + h; y = Math.max(0, Math.min(bottom - LEAST, y + dy)); h = bottom - y; }
    if (side.includes("bottom")) h = Math.min(H - y, Math.max(LEAST, h + dy));
    setPlace(g.n, { x, y, w, h });
    move();
  }, good => { if (!good) Object.assign(g.n, was); save(); });
}
function magnet(r, n, e) {                            // lines a window up with the page and the other windows when it comes close. Alt turns that off
  if (e.altKey) return r;
  const W = stage.clientWidth, H = stage.clientHeight, xs = [0, W - r.w], ys = [0, H - r.h];
  for (const g of drawn.groups) if (g.window && g.n !== n) {
    xs.push(g.x, g.x + g.w - r.w, g.x + g.w + state.gap, g.x - state.gap - r.w);
    ys.push(g.y, g.y + g.h - r.h, g.y + g.h + state.gap, g.y - state.gap - r.h);
  }
  const near = (v, most, list) => Math.max(0, Math.min(most, list.find(l => Math.abs(l - v) < NEAR) ?? v));
  return { ...r, x: near(r.x, W - r.w, xs), y: near(r.y, H - r.h, ys) };
}
export function startMove(e, g) {                            // a tab, or a whole group by the empty part of its strip
  if (e.button || e.target.closest(".small")) return;
  const name = e.target.closest(".tab")?.dataset.name, all = shown(g.n);
  if (again(e, g.n)) { fill(full() ? null : name || openTab(g.n)); return; }      // a double click fills the page, or shows all windows again
  if (state.current !== (state.current = name || openTab(g.n))) redraw();
  if (name) pick(g.n, name); else if (raise(g.n)) save();
  if (full()) return;                                 // there is nowhere to move it
  const names = name ? [name] : all, open = name || openTab(g.n), was = oldPlace(g.n);
  const moved = g.window && names.length === all.length;      // a whole window goes with the pointer itself. Anything else is shown as an outline
  const says = names.length > 1 ? `${label(open)} and ${names.length - 1} more` : label(open);
  const r = stage.getBoundingClientRect(), px = e.clientX - r.left - g.x, py = e.clientY - r.top - g.y;
  let to = null, at = null, key = null;
  start(e, (_dx, _dy, x, y, ev) => {
    const W = stage.clientWidth, H = stage.clientHeight;
    to = target(x, y, g.n, names);
    if (to) {
      const now = JSON.stringify(to);
      if (now !== key) { key = now; at = to.at || outcome(to, names, open); }
    } else {                                          // it floats: where it was held stays under the pointer
      key = null;
      const w = g.window ? g.w : Math.min(g.w, W * .5), h = g.window ? g.h : Math.min(g.h, H * .6);
      at = magnet({ w, h, x: x - (moved ? px : Math.min(px, w - 40)), y: y - py }, g.n, ev);
      if (moved) { setPlace(g.n, at); move(); }
    }
    point(to || !moved ? at : null, to?.line, to?.says ? `${says}, ${to.says}` : says, !!to);
  }, good => {
    if (!good || !at) { if (g.window) Object.assign(g.n, was); redraw(); return; }
    // Nothing slides after a drop: the outline already showed where it lands
    if (to?.snap) { setPlace(g.n, at); save(); } else if (to) { drop(to, names, open); save(); } else if (moved) save(); else float(names, at, open, true);
  });
}
export function float(names, r, open, dropped) {             // as a window, at a place on the stage
  const W = stage.clientWidth, H = stage.clientHeight, w = Math.min(r.w, W * .5), h = Math.min(r.h, H * .6);
  let { x, y } = r;
  while (drawn.groups.some(g => g.window && Math.abs(g.x - x) < 4 && Math.abs(g.y - y) < 4)) { x += 24; y += 24; }       // not right on another window
  take(names); tidy();
  state.layout.windows.push(setPlace({ tabs: names, open }, { w, h, x: Math.max(0, Math.min(W - w, x)), y: Math.max(0, Math.min(H - h, y)) }));
  save(!dropped);
}
// The places to drop on are drawn while something is moved: around the middle of the part under the pointer, and at the sides of the page.
// This gives what a drop here would do, as drop() takes it. Nothing means that it floats, so nothing docks by accident.
// A window that is pushed against the left or right edge of the page takes that half of it, or a quarter near a corner. It stays a window.
function target(x, y, from, names) {
  const W = stage.clientWidth, H = stage.clientHeight, whole = names.length === shown(from).length;
  const stays = n => shown(n).find(t => !names.includes(t));      // a view that is still there after the drop. It names its group
  const g = drawn.groups.filter(g => !(whole && g.n === from && g.window)).sort((a, b) => b.z - a.z).find(g => x >= g.x && x <= g.x + g.w && y >= g.y && y <= g.y + g.h);
  const other = g && !(whole && g.n === from), spots = [];
  if (state.layout.windows.includes(from) || leaves(state.layout.docked).some(stays)) {
    spots.push({ side: "left", x: 22, y: H / 2, reach: 22 }, { side: "right", x: W - 22, y: H / 2, reach: 22 }, { side: "top", x: W / 2, y: 22, reach: 22 }, { side: "bottom", x: W / 2, y: H - 22, reach: 22 });
    for (const s of spots) s.says = `at the ${s.side} of the page`;
  }
  if (other) {
    const cx = g.x + g.w / 2, cy = g.y + (g.strip + g.h) / 2, into = stays(g.n);
    if (g.n !== from) spots.push({ into, x: cx, y: cy, says: "with " + label(into) });
    if (!g.window && g.w >= 190 && g.h - g.strip >= 190)
      for (const [side, dx, dy, says] of [["left", -1, 0, "left of "], ["right", 1, 0, "right of "], ["top", 0, -1, "above "], ["bottom", 0, 1, "below "]])
        spots.push({ side, beside: into, x: cx + dx * SPOT, y: cy + dy * SPOT, says: says + label(into) });
  }
  const on = spots.find(s => Math.abs(x - s.x) <= (s.reach || SPOT / 2) && Math.abs(y - s.y) <= (s.reach || SPOT / 2));
  mark(spots, on);
  if (on) return { into: on.into, side: on.side, beside: on.beside, says: on.says };
  if (whole && state.layout.windows.includes(from) && (x <= 2 || x >= W - 2)) {
    const where = (y < H / 4 ? "top " : y > H * 3 / 4 ? "bottom " : "") + (x <= 2 ? "left" : "right");
    return { snap: where, at: part(where), says: where.includes(" ") ? where + " corner of the page" : where + " half of the page" };
  }
  if (other && y < g.y + g.strip) {                   // on the tabs: between two of them, or after the last
    const r = stage.getBoundingClientRect(), tabs = [...g.el.querySelectorAll(".tab")], end = tabs.at(-1).getBoundingClientRect().right - r.left;
    const next = tabs.find(t => { const b = t.getBoundingClientRect(); return x + r.left < b.left + b.width / 2; });
    const line = next ? next.getBoundingClientRect().left - r.left : end;
    if (x <= end + 48) return { into: stays(g.n), before: next?.dataset.name, line: true, at: { x: line - 2, y: g.y + 6, w: 3, h: g.strip - 12 } };
  }
  return null;
}
function outcome(to, names, open) {                   // where the views would be after a drop. It is tried on a copy of the layout
  const real = state.layout;
  state.layout = structuredClone(real);
  try { drop(to, names, open); return arrange().groups.find(g => g.n.tabs.includes(names[0])); } finally { state.layout = real; }
}
let marks = "";         // the places to drop on that are drawn now
function mark(spots, on) {
  const now = JSON.stringify(spots);
  if (now !== marks) {
    marks = now;
    stage.querySelectorAll(".spot").forEach(e => e.remove());
    stage.append(...spots.map(s => put(el("div", `spot ${s.into ? "middle" : s.side}${s.reach ? " page" : ""}`), { x: s.x - 16, y: s.y - 16, w: 32, h: 32 }, 9001)));
  }
  stage.querySelectorAll(".spot").forEach((e, i) => e.classList.toggle("on", spots[i] === on));
}
function point(at, line, label, glide) {              // shows where a drop would put it
  if (!at) { hint.hidden = true; return; }
  hint.className = (line ? "line" : "") + (glide && !hint.hidden ? " glide" : "");
  hint.dataset.label = label;
  put(hint, at, 9000); hint.hidden = false;
}
