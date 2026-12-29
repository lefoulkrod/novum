// ---- drawing. The iframes never move in the page, only on it, because moving one would load it again ----

import { $, el, icon, stage, state } from "./common.js";
import { drag, startBar, startEdge, startMove } from "./drag.js";
import { pulse } from "./launcher.js";
import { choose, chooseBar } from "./menus.js";
import { first, save } from "./sync.js";
import { LEAST, everywhere, fold, label, leaves, openTab, raise, ready, remember, shown, size, take, thin, tidy } from "./tree.js";
import { frameFor, frames } from "./views.js";

export let GAP = 8;            // --gap in the style
export let groups = [];        // what is drawn: the windows and docked parts
export let small = false;      // if this is a phone

export function arrange() {                                  // the tree as rectangles on the stage
  const W = stage.clientWidth, H = stage.clientHeight, bars = [];
  let groups = [];
  const place = (n, x, y, w, h) => {
    if (n.tabs) { groups.push({ n, x, y, w, h, z: 1 }); return; }
    const list = shown(n), row = !!n.row, all = list.reduce((a, k) => a + size(k), 0), room = (row ? w : h) - GAP * (list.length - 1);
    let at = row ? x : y;
    list.forEach((k, i) => {
      const part = room * size(k) / all;
      if (row) place(k, at, y, part, h); else place(k, x, at, w, part);
      at += part;
      if (i < list.length - 1) bars.push({ row, a: k, b: list[i + 1], each: all / room, x: row ? at : x, y: row ? y : at, w: row ? GAP : w, h: row ? h : GAP });
      at += GAP;
    });
  };
  if (state.layout.fill && ready(state.layout.fill)) {      // one view is the whole page
    groups.push({ n: { tabs: [state.layout.fill], open: state.layout.fill }, x: 0, y: 0, w: W, h: H, z: 1, whole: true });
  } else if (small) {   // a phone: everything is a tab
    const names = everywhere().flatMap(shown);
    if (names.length) groups.push({ n: { tabs: names, open: names.includes(state.front) ? state.front : names.find(t => leaves(first.docked).at(-1)?.tabs.includes(t)) ?? names[0] }, x: 0, y: 0, w: W, h: H, z: 1 });
  } else {
    if (state.layout.docked && shown(state.layout.docked).length) place(state.layout.docked, 0, 0, W, H);
    const last = state.layout.windows.findLast(n => shown(n).length && !n.minimized);
    state.layout.windows.forEach((n, i) => {
      if (!shown(n).length || n.minimized) return;
      const w = Math.min(W, Math.max(160, (n.width ?? 45) / 100 * W)), h = Math.min(H, Math.max(LEAST, (n.height ?? 55) / 100 * H));
      groups.push({ n, w, h, x: Math.max(0, Math.min(W - w, (n.left ?? 25) / 100 * W)), y: Math.max(0, Math.min(H - h, (n.top ?? 20) / 100 * H)), z: 10 + 3 * i, window: true, front: n === last });
    });
    const only = state.big && groups.find(g => shown(g.n).includes(state.big));
    if (only) { groups = [Object.assign(only, { x: 0, y: 0, w: W, h: H, big: true })]; bars.length = 0; }
  }
  return { groups, bars };
}
const order = document.head.appendChild(document.createElement("style"));
let lifted = new Set(), before = new Map();
const ids = new Map(), id = name => ids.get(name) ?? ids.set(name, ids.size).size - 1;      // a number for each view, for a name that a style can hold
export function draw() {
  if (!state.layout) return;
  const focus = document.activeElement?.dataset?.key;
  document.body.classList.toggle("whole", !!(state.layout.fill && ready(state.layout.fill)));
  document.body.classList.toggle("thin", thin());
  $("#collapse").title = $("#collapse").ariaLabel = thin() ? "Show the whole bar" : "Collapse this bar";
  small = stage.clientWidth < 640;
  const gap = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--gap"));
  GAP = gap >= 0 ? gap : 8;
  const all = arrange();
  groups = all.groups;
  if (!groups.some(g => g.big)) state.big = null;

  stage.querySelectorAll(".group, .bar, .edge").forEach(e => e.remove());
  for (const b of all.bars) {
    const held = drag?.on && drag.bar?.a === b.a && drag.bar.b === b.b;
    const e = el("div", `bar ${b.row ? "upright" : "level"}${held ? " on" : ""}`, { onpointerdown: ev => startBar(ev, b), oncontextmenu: ev => chooseBar(ev, b) });
    e.style.cursor = b.row ? "col-resize" : "row-resize";
    put(e, b, 2); stage.append(e);
  }
  for (const g of groups) {
    stage.append(put(g.el = drawGroup(g), g, g.z));
    g.strip = g.el.clientTop + g.el.firstChild.offsetHeight;     // measured, because a style can change it
    const tabs = g.el.querySelector(".tabs"), on = tabs.querySelector(".on");
    if (on) tabs.scrollLeft = on.offsetLeft + on.offsetWidth - tabs.offsetLeft - tabs.clientWidth;      // the open tab is in sight
    if (g.window && !g.big) stage.append(...drawEdges(g));
  }
  $("#empty").hidden = groups.length > 0;
  $("#shelf").replaceChildren(...state.layout.windows.filter(n => n.minimized && shown(n).length && !small).map(n => {      // the minimized windows
    const name = openTab(n), b = el("button", "", { innerHTML: icon("float"), title: `Show ${label(name)} again`, onclick: () => { state.current = name; fold(n, false); } });
    b.append(el("span", "", { textContent: shown(n).length > 1 ? `${label(name)} +${shown(n).length - 1}` : label(name) }));
    b.style.viewTransitionName = "group-" + id(name);       // morph shrinks the window into it
    return b;
  }));

  const placed = new Set([...everywhere().flatMap(shown), ...groups.flatMap(g => shown(g.n))]);
  for (const [name, f] of frames) if (!placed.has(name)) { f.remove(); f.next?.remove(); frames.delete(name); }
  for (const f of frames.values()) { f.style.visibility = "hidden"; f.style.viewTransitionName = ""; }
  // For morph. On the way, a window stays above what is docked, with its shadow, and so does one that was a window until now.
  // One that gets smaller has its new size at once and only slides. One that gets bigger grows over what it shows.
  const now = new Set(groups.filter(g => g.window).map(g => id(openTab(g.n)))), rules = [], sizes = new Map();
  const keep = (old, r) => (old?.w > r.w + .5 ? ` width: ${r.w}px !important;` : "") + (old?.h > r.h + .5 ? ` height: ${r.h}px !important;` : "");
  for (const g of groups) {
    const name = openTab(g.n), f = frameFor(name), i = id(name), old = before.get(i), z = g.z + (now.has(i) || lifted.has(i) ? 1000 : 0);
    const r = { x: g.x + g.el.clientLeft, y: g.y + g.strip, w: g.el.clientWidth, h: g.h - g.strip - g.el.clientTop };
    f.style.visibility = "visible";
    f.style.viewTransitionName = "view-" + i; g.el.style.viewTransitionName = "group-" + i;
    for (const one of [f, f.next]) if (one) put(one, r, g.z + 1);
    rules.push(`::view-transition-group(group-${i}) { z-index: ${z}; border-radius: var(--window-radius); overflow: clip; outline: 1px solid var(--color-line); outline-offset: -1px;${g.window ? " box-shadow: var(--shadow-lg);" : ""}${keep(old?.group, g)} }`,
      `::view-transition-group(view-${i}) { z-index: ${z + 1};${keep(old?.view, r)} }`);
    sizes.set(i, { group: { w: g.w, h: g.h }, view: r });
  }
  order.textContent = rules.join("\n"); before = sizes; lifted = now;
  if (focus) stage.querySelector(`[data-key="${CSS.escape(focus)}"]`)?.focus();
}
const calm = matchMedia("(prefers-reduced-motion: reduce)");
export function morph() {                                    // draw, and let the browser slide what moved to its new place
  if (!document.startViewTransition || calm.matches || drag || document.hidden) return draw();
  let drawn = false;
  document.startViewTransition(() => { drawn = true; draw(); }).ready.catch(() => {});      // it is skipped when the next one starts
  setTimeout(() => drawn || draw(), 300);             // a page that is not being painted would wait for this
}
export function put(e, r, z) {
  Object.assign(e.style, { left: r.x + "px", top: r.y + "px", width: Math.max(0, r.w) + "px", height: Math.max(0, r.h) + "px", zIndex: z });
  return e;
}
function drawGroup(g) {
  const box = el("div", "group" + (g.window ? " window" : "") + (g.front ? " front" : "") + (shown(g.n).includes(state.current) ? " active" : "") + (shown(g.n).includes(pulse) ? " found" : "")), strip = el("div", "strip"), tabs = el("div", "tabs");
  const button = (name, label, act) => el("button", "small", { innerHTML: icon(name), title: label, ariaLabel: label, onclick: act });
  const all = shown(g.n), on = openTab(g.n);
  tabs.role = "tablist";
  for (const name of all) {
    const t = el("div", "tab" + (name === on ? " on" : "")), b = el("button", "", { textContent: label(name), role: "tab", ariaSelected: name === on });
    t.dataset.name = b.dataset.key = name; b.dataset.label = label(name);
    b.onclick = () => pick(g.n, name);
    b.onkeydown = e => {                              // the arrow keys go from tab to tab
      const to = all[all.indexOf(name) + ({ ArrowLeft: -1, ArrowRight: 1 }[e.key] || 0)];
      if (!to || to === name) return;
      e.preventDefault(); pick(g.n, to);
      stage.querySelector(`[data-key="${CSS.escape(to)}"]`)?.focus();
    };
    t.append(b, button("close", "Close " + label(name), () => close(name)));
    tabs.append(t);
  }
  tabs.onwheel = e => { tabs.scrollLeft += e.deltaY || e.deltaX; };
  strip.onauxclick = e => { const name = e.button === 1 && e.target.closest(".tab")?.dataset.name; if (name) close(name); };      // the middle button closes a tab
  strip.append(tabs, el("div", "space"));
  if (!small) {
    const more = button("more", "Move or close " + label(on), () => { const r = more.getBoundingClientRect(); choose(r.left, r.bottom + 4, g.n, on, more); });
    more.ariaHasPopup = "menu";
    if (g.window && !g.big) strip.append(button("minimize", "Minimize", () => fold(g.n, true)));
    strip.append(more, button(g.big ? "back" : "fill", g.big ? "Back to its place" : "Fill the page", () => { state.big = g.big ? null : on; morph(); }));
    strip.onpointerdown = e => startMove(e, g);
    strip.oncontextmenu = e => { e.preventDefault(); choose(e.clientX, e.clientY, g.n, e.target.closest(".tab")?.dataset.name); };      // a tab, or all of them by the empty part
  }
  box.append(strip);
  return box;
}
function drawEdges(g) {                               // over the view, and a little outside the window
  const OUT = 5, THICK = 8, CORNER = 16, { x, y, w, h } = g;
  const sides = { top: "ns", bottom: "ns", left: "ew", right: "ew", "top left": "nwse", "bottom right": "nwse", "top right": "nesw", "bottom left": "nesw" };
  return Object.entries(sides).map(([side, cursor]) => {
    const both = side.includes(" "), t = both ? CORNER : THICK, e = el("div", "edge", { onpointerdown: ev => startEdge(ev, g, side) });
    e.style.cursor = cursor + "-resize";
    return put(e, { x: side.includes("right") ? x + w + OUT - t : x - OUT, y: side.includes("bottom") ? y + h + OUT - t : y - OUT,
      w: side === "top" || side === "bottom" ? w + 2 * OUT : t, h: side === "left" || side === "right" ? h + 2 * OUT : t }, g.z + 2);
  });
}
export function pick(n, name) {
  state.current = name;
  if (small) { state.front = name; draw(); return; }
  if (state.big) state.big = name;
  if (openTab(n) === name && !raise(n)) return;
  n.open = name; raise(n); save();
}
export function close(...names) {
  for (const name of names) { remember(name); take([name]); tidy(); }
  state.layout.closed.push(...names); save(true);
}
