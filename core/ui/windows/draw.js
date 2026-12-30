// ---- drawing. The iframes never move in the page, only on it, because moving one would load it again ----

import { $, el, icon, stage, state } from "./common.js";
import { chooseSpace, launch } from "./command-center.js";
import { drag, moveBar, startBar, startEdge, startMove } from "./drag.js";
import { choose, chooseBar } from "./menus.js";
import { drawn, edgeAt, placeBar, placeView, put } from "./place.js";
import { settingUp } from "./setup.js";
import { enter, wanted, wants } from "./spaces.js";
import { arrange, close, everywhere, fill, full, label, leaves, minimize, openTab, others, pick, show, shown, thin } from "./tree.js";
import { frameFor, frames, tell } from "./views.js";

const order = document.head.appendChild(document.createElement("style"));
let lifted = new Set(), before = new Map();
const ids = new Map(), id = name => ids.get(name) ?? ids.set(name, ids.size).size - 1;      // a number for each view, for a name that a style can hold
export function draw() {
  if (!state.layout) return;
  const focus = document.activeElement?.dataset?.at;
  state.small = stage.clientWidth < 640;
  document.body.classList.toggle("full", !!full());
  document.body.classList.toggle("thin", thin());
  $("#collapse").title = $("#collapse").ariaLabel = thin() ? "Show the whole bar" : "Collapse this bar";
  const gap = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--gap"));
  state.gap = gap >= 0 ? gap : 8;
  const { groups, bars } = Object.assign(drawn, arrange());

  stage.querySelectorAll(".group, .bar, .edge").forEach(e => e.remove());
  for (const b of bars) {
    const open = n => leaves(n).map(openTab).filter(Boolean), what = `${open(b.a).map(label).join(", ")} and ${open(b.b).map(label).join(", ")}`;
    b.el = el("div", `bar ${b.row ? "upright" : "level"}`, { role: "separator", tabIndex: 0, ariaOrientation: b.row ? "vertical" : "horizontal", ariaLabel: "Between " + what,
      onpointerdown: ev => startBar(ev, b), onkeydown: ev => moveBar(ev, b), oncontextmenu: ev => chooseBar(ev, b) });
    b.el.dataset.at = `bar ${open(b.a)[0]} ${open(b.b)[0]}`;
    b.el.style.cursor = b.row ? "col-resize" : "row-resize";
    placeBar(b); stage.append(b.el);
  }
  for (const g of groups) {
    g.frame = frameFor(openTab(g.n));
    g.frame.before(put(g.el = drawGroup(g), g, g.z));       // the Tab key goes from the tabs into their view
    g.strip = g.el.clientTop + g.el.firstChild.offsetHeight;     // measured, because a style can change it
    g.line = { left: g.el.clientLeft, top: g.el.clientTop, both: g.el.offsetWidth - g.el.clientWidth };
    const tabs = g.el.querySelector(".tabs"), on = tabs.querySelector(".on");
    if (on) tabs.scrollLeft = on.offsetLeft + on.offsetWidth - tabs.offsetLeft - tabs.clientWidth;      // the open tab is in sight
    if (g.window) stage.append(...g.edges = drawEdges(g));
  }
  $("#empty").hidden = groups.length > 0;
  $("#shelf").replaceChildren(...state.layout.windows.filter(n => n.minimized && shown(n).length && !state.small).map(n => {      // the minimized windows
    const name = openTab(n), b = el("button", "", { innerHTML: icon("float"), title: `Show ${label(name)} again`, onclick: () => { state.current = name; show(name); } });
    b.append(el("span", "", { textContent: shown(n).length > 1 ? `${label(name)} +${shown(n).length - 1}` : label(name) }));
    b.style.viewTransitionName = "group-" + id(name);       // morph shrinks the window into it
    return b;
  }));

  for (const g of groups) wanted.delete(openTab(g.n));
  drawSpaces();
  for (const n of others().flatMap(everywhere)) if (openTab(n)) frameFor(openTab(n));       // the other spaces are ready, and what is in them keeps running
  const placed = new Set([...state.page.spaces.flatMap(everywhere).flatMap(shown), ...groups.flatMap(g => shown(g.n))]);
  for (const [name, f] of frames) if (!placed.has(name)) { f.remove(); f.next?.remove(); frames.delete(name); }
  const open = new Set(groups.map(g => g.frame));
  for (const f of frames.values()) {
    f.style.visibility = open.has(f) ? "visible" : "hidden"; f.style.viewTransitionName = "";
    if (f.open !== open.has(f)) { f.open = open.has(f); tell(f); }
  }
  // For morph. On the way, a window stays above what is docked, with its shadow, and so does one that was a window until now.
  // One that gets smaller has its new size at once and only slides. One that gets bigger grows over what it shows.
  const now = new Set(groups.filter(g => g.window).map(g => id(openTab(g.n)))), rules = [], sizes = new Map();
  const keep = (old, r) => (old?.w > r.w + .5 ? ` width: ${r.w}px !important;` : "") + (old?.h > r.h + .5 ? ` height: ${r.h}px !important;` : "");
  for (const g of groups) {
    const i = id(openTab(g.n)), old = before.get(i), z = g.z + (now.has(i) || lifted.has(i) ? 1000 : 0), r = placeView(g);
    g.frame.id = "view-" + i;
    g.frame.style.viewTransitionName = "view-" + i; g.el.style.viewTransitionName = "group-" + i;
    rules.push(`::view-transition-group(group-${i}) { z-index: ${z}; border-radius: var(--window-radius); overflow: clip; outline: 1px solid var(--color-line); outline-offset: -1px;${g.window ? " box-shadow: var(--shadow-lg);" : ""}${keep(old?.group, g)} }`,
      `::view-transition-group(view-${i}) { z-index: ${z + 1};${keep(old?.view, r)} }`);
    sizes.set(i, { group: { w: g.w, h: g.h }, view: r });
  }
  order.textContent = rules.join("\n"); before = sizes; lifted = now;
  if (focus) stage.querySelector(`[data-at="${CSS.escape(focus)}"]`)?.focus();
}
function drawSpaces() {                               // the bar on top has the names of the pinned ones. The button of the command center has the name of this one, if it is not pinned
  const all = state.page.spaces, name = all.length > 1 && !state.layout.pinned ? state.layout.name : null, find = $("#find");
  find.classList.toggle("space", !!name); find.classList.toggle("wants", others().some(s => !s.pinned && wants(s)));      // a dot: another space needs the user
  $("#find span").textContent = name ?? "Search";
  $("#spaces").replaceChildren(...all.length < 2 ? [] : all.filter(s => s.pinned).map(s => {
    const on = s === state.layout, menu = e => { e.preventDefault(); chooseSpace(b, s); };
    const b = el("button", (on ? "on" : "") + (wants(s) ? " wants" : ""), { onclick: e => { if (on) menu(e); else enter(s); }, oncontextmenu: menu, title: wants(s) ? `${label(wants(s))} needs you` : "" });
    b.append(el("span", "", { textContent: s.name })); b.firstChild.dataset.label = s.name;
    if (on) b.ariaCurrent = "true";
    return b;
  }));
}
const calm = matchMedia("(prefers-reduced-motion: reduce)");
function morph() {                                    // draw, and let the browser slide what moved to its new place
  // Meanwhile nothing on the page can be clicked. So not when there was nothing before, or when nobody sees it
  if (!document.startViewTransition || calm.matches || drag || document.hidden || !drawn.groups.length || settingUp()) return draw();
  let done = false;
  document.startViewTransition(() => { done = true; draw(); }).ready.catch(() => {});      // it is skipped when the next one starts
  setTimeout(() => done || draw(), 300);             // a page that is not being painted would wait for this
}
function drawGroup(g) {
  const box = el("div", "group" + (g.window ? " window" : "") + (g.front ? " front" : "") + (shown(g.n).includes(state.current) ? " active" : "") + (shown(g.n).includes(state.found) ? " found" : "")), strip = el("div", "strip"), tabs = el("div", "tabs");
  const all = shown(g.n), on = openTab(g.n);
  const button = (name, label, act) => {
    const b = el("button", "small", { innerHTML: icon(name), title: label, ariaLabel: label, onclick: act });
    b.dataset.at = `${name} ${on}`;
    return b;
  };
  tabs.role = "tablist";
  for (const name of all) {
    const t = el("div", "tab" + (name === on ? " on" : "")), b = el("button", "", { textContent: label(name), role: "tab", ariaSelected: name === on, tabIndex: name === on ? 0 : -1, ariaKeyShortcuts: "Delete" });
    t.dataset.name = b.dataset.key = name; b.dataset.at = "tab " + name; b.dataset.label = label(name);
    if (name === on) b.setAttribute("aria-controls", "view-" + id(name));
    b.onclick = () => pick(g.n, name);
    b.onkeydown = e => {                              // all tabs of a group are one stop for the Tab key. The arrow keys go from one to the other
      if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
      const at = all.indexOf(name), to = { ArrowLeft: all[at - 1], ArrowRight: all[at + 1], Home: all[0], End: all.at(-1), Delete: all[at + 1] ?? all[at - 1] }[e.key];
      if (to && to !== name) {
        e.preventDefault(); pick(g.n, to);
        stage.querySelector(`[data-at="${CSS.escape("tab " + to)}"]`)?.focus();
      }
      if (e.key === "Delete") close(name);
    };
    const x = button("close", "Close " + label(name), () => close(name));
    x.tabIndex = -1; x.dataset.at = "close " + name;
    t.append(b, x);
    tabs.append(t);
  }
  tabs.onwheel = e => { tabs.scrollLeft += e.deltaY || e.deltaX; };
  strip.onauxclick = e => { const name = e.button === 1 && e.target.closest(".tab")?.dataset.name; if (name) close(name); };      // the middle button closes a tab
  strip.append(tabs, button("plus", "Open a view here", () => launch(on)), el("div", "space"));
  if (!state.small) {
    const more = button("more", "Move or close " + label(on), () => { const r = more.getBoundingClientRect(); choose(r.left, r.bottom + 4, g.n, on, more); });
    more.ariaHasPopup = "menu";
    if (g.window) strip.append(button("minimize", "Minimize", () => minimize(g.n)));
    const page = full() ? button("back", "Show all windows", () => fill(null)) : button("fill", "Fill the page", () => fill(on));
    page.dataset.at = "fill " + on;                   // it keeps the focus when it turns into the other one
    strip.append(more, page);
    strip.onpointerdown = e => startMove(e, g);
    strip.oncontextmenu = e => { e.preventDefault(); choose(e.clientX, e.clientY, g.n, e.target.closest(".tab")?.dataset.name); };      // a tab, or all of them by the empty part
  }
  box.append(strip);
  return box;
}
function drawEdges(g) {
  const sides = { top: "ns", bottom: "ns", left: "ew", right: "ew", "top left": "nwse", "bottom right": "nwse", "top right": "nesw", "bottom left": "nesw" };
  return Object.entries(sides).map(([side, cursor]) => {
    const e = el("div", "edge", { side, onpointerdown: ev => startEdge(ev, g, side) });
    e.style.cursor = cursor + "-resize";
    return put(e, edgeAt(g, side), g.z + 2);
  });
}
addEventListener("redraw", e => { if (e.detail) morph(); else draw(); });
