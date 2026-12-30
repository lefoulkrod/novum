// This page is only the window system. It knows nothing about what is in the windows: those are the views of apps, each in an iframe. The layout is a tree:
//   docked:  {row: [...]}, {column: [...]} or {tabs: [names], open: name}, each with a size compared to the ones beside it
//   windows: [{tabs, open, left, top, width, height}], in percent, the last one is in front. One with minimized: true is only a button in the bar on top, and in the command center
//   fill:    the name of a view that is the whole page under the bar on top, with the tabs beside it. The rest keeps its place
// That is one space. The file has a list of them, spaces, each with a name, and the user switches between them. With only one, nothing on the page says so.
//   space:   the name of the one that is on the page
//   closed:  names of views that do not open by themselves
//   header:  "thin" makes the bar on top a thin strip
// A file with a mistake in it changes nothing. The look that the user picked and /home/agent/style.css are added to this page, if there are any.
// The tokens that it sets in a :root rule are also sent to the views, so that one file restyles everything.

import { redraw, save, stage, state } from "./common.js";

export const LEAST = 90;       // pixels: the least that a view is wide or high

export const label = name => state.views.find(v => v.name === name)?.title ?? name;
export const ready = name => state.views.find(v => v.name === name && !v.problem);
export const kids = n => n.row || n.column;
export const shown = n => n.tabs ? n.tabs.filter(ready) : kids(n).filter(k => shown(k).length);
export const openTab = n => { const s = shown(n); return s.includes(n.open) ? n.open : s[0]; };
export const leaves = n => !n ? [] : n.tabs ? [n] : kids(n).flatMap(leaves);
export const everywhere = (space = state.layout) => [...leaves(space.docked), ...space.windows];
export const has = (space, name) => everywhere(space).some(n => n.tabs.includes(name));
export const others = () => state.page.spaces.filter(s => s !== state.layout);
export const homeOf = name => everywhere().find(n => n.tabs.includes(name));
export const parentOf = (n, at = state.layout.docked) => !at || at.tabs ? null : kids(at).includes(n) ? at : kids(at).map(k => parentOf(n, k)).find(Boolean) || null;
export const size = n => n.size ?? 1;

export function take(names) {
  for (const n of everywhere()) n.tabs = n.tabs.filter(t => !names.includes(t));
  state.page.closed = state.page.closed.filter(t => !names.includes(t));
}
export function tidy(n = state.layout.docked, top = true) {        // drop what is empty, and rows and columns of one
  if (n && !n.tabs) {
    const key = n.row ? "row" : "column";
    n[key] = n[key].map(k => tidy(k, false)).filter(Boolean);
    if (n[key].length < 2) n = n[key].length ? Object.assign(n[key][0], { size: size(n) }) : null;
  } else if (n && !n.tabs.length) n = null;
  if (top) { state.layout.docked = n; state.layout.windows = state.layout.windows.filter(w => w.tabs.length); }
  return n;
}
function dock(group, side, beside) {                  // next to another part, or at a side of the whole page
  const key = side === "left" || side === "right" ? "row" : "column", first = side === "left" || side === "top";
  const target = beside || state.layout.docked;
  if (!target) { state.layout.docked = group; return; }
  const up = parentOf(target);
  if (!beside && target[key]) {                       // one more in the row or column that is the whole page
    const all = target[key].reduce((a, k) => a + size(k), 0), share = Math.min(.3, 1 / (target[key].length + 1));
    group.size = all * share / (1 - share);
    target[key].splice(first ? 0 : target[key].length, 0, group);
  } else if (up?.[key]) {
    group.size = target.size = size(target) / 2;
    up[key].splice(up[key].indexOf(target) + (first ? 0 : 1), 0, group);
  } else {
    const both = { [key]: first ? [group, target] : [target, group], size: size(target) };
    group.size = beside ? 1 : 3 / 7;                  // half of the part it is beside, or a third of the page
    target.size = 1;
    if (!up) state.layout.docked = both; else { const list = kids(up); list[list.indexOf(target)] = both; }
  }
}
// Puts views somewhere else. {into, before} is with the tabs of the group that has the view into, before one of them or after the last.
// {side, beside} is at a side of the group that has the view beside, or of the whole page if there is none.
export function drop(to, names, open) {
  const home = homeOf(to.into ?? to.beside);
  let before = to.before;
  while (before && names.includes(before)) before = home.tabs[home.tabs.indexOf(before) + 1];
  take(names); tidy();
  if (to.side) dock({ tabs: names, open }, to.side, home);
  else { home.tabs.splice(before ? home.tabs.indexOf(before) : home.tabs.length, 0, ...names); home.open = open; raise(home); }
  tidy();
}
export function arrive(name) {                               // where a view goes that has no place yet
  if (leaves(state.first.docked)[0]?.tabs.includes(name)) return dock({ tabs: [name] }, "left");
  const last = state.layout.docked?.row?.at(-1);
  if (last?.tabs && !last.tabs.some(t => leaves(state.first.docked).some(n => n.tabs.includes(t)))) { last.tabs.push(name); last.open = name; return; }
  const group = { tabs: [name] };
  dock(group, "right");
  const list = state.layout.docked.row;
  if (list) group.size = Math.max(...list.filter(k => k !== group).map(size));
}
export const was = new Map();   // where the views were that the user closed, the last one last
export function remember(name) {                             // before a view is closed
  const n = homeOf(name), up = parentOf(n), list = up ? shown(up) : [], at = list.indexOf(n), other = list[at ? at - 1 : 1];
  was.delete(name);
  if (shown(n).length > 1) was.set(name, { mate: shown(n).find(t => t !== name), before: n.tabs[n.tabs.indexOf(name) + 1] });
  else if (state.layout.windows.includes(n)) was.set(name, { place: oldPlace(n) });
  else if (other) was.set(name, { other, side: up.row ? (at ? "right" : "left") : (at ? "bottom" : "top"), sizes: [size(n), size(other)] });
}
function back(name) {                                 // puts a closed view where it was, if that place is still there
  const w = was.get(name);
  was.delete(name);
  if (w?.mate && homeOf(w.mate)) drop({ into: w.mate, before: w.before }, [name], name);
  else if (w?.place) { take([name]); state.layout.windows.push({ tabs: [name], ...w.place }); }
  else if (w?.other && (w.other === state.layout.docked || parentOf(w.other))) {
    const group = { tabs: [name] };
    take([name]); dock(group, w.side, w.other);
    [group.size, w.other.size] = w.sizes;
  } else return false;
  return true;
}
export function pick(n, name) {
  state.current = name;
  if (state.small) { state.front = name; redraw(); return; }
  if (openTab(n) === name && !raise(n)) return;
  n.open = name; raise(n);
  if (full()) state.layout.fill = name;
  save();
}
export function close(...names) {
  const { fill } = state.layout, home = names.includes(fill) && homeOf(fill);
  for (const name of names) { if (homeOf(name)) remember(name); take([name]); tidy(); }
  if (names.includes(fill)) { const next = home && openTab(home); if (next) state.layout.fill = next; else delete state.layout.fill; }      // the next tab is the whole page then
  state.page.closed.push(...names.filter(name => !others().some(s => has(s, name)))); save(true);
}
export function show(name) {
  if (!ready(name)) return;
  const old = JSON.stringify(state.layout);
  let n = homeOf(name);
  if (!n) { if (!back(name)) { take([name]); arrive(name); } n = homeOf(name); }
  delete n.minimized;
  n.open = name;
  raise(n);
  if (full()) state.layout.fill = name;
  if (old !== JSON.stringify(state.layout)) save(true); else redraw(true);
}
export function join(name, mate) {                    // shows a view as a tab beside another one, from wherever it is
  const home = homeOf(mate);
  if (!home || home.tabs.includes(name)) return show(name);
  drop({ into: mate }, [name], name);
  if (full()) state.layout.fill = name;
  save(true);
}
export function raise(n) {
  const i = state.layout.windows.indexOf(n);
  if (i < 0 || i === state.layout.windows.length - 1) return false;
  state.layout.windows.push(...state.layout.windows.splice(i, 1));
  return true;
}
export function minimize(n) {                         // a window becomes a button in the bar on top. show() brings it back
  n.minimized = true;
  save(true);
}
export const full = () => !state.small && state.layout?.fill && ready(state.layout.fill) ? state.layout.fill : null;      // the view that is the whole page. On a phone every view is, so there it is only the first one
export function fill(name) {                          // the page with a view, or show all windows again if none is given
  if (name) state.layout.fill = name; else delete state.layout.fill;
  save(true);
}
export const thin = () => state.page?.header === "thin";
export function collapse() {                          // the bar on top becomes a thin strip, or comes back
  if (thin()) delete state.page.header; else state.page.header = "thin";
  save();
}
export function arrange() {                                  // the tree as rectangles on the stage
  const W = stage.clientWidth, H = stage.clientHeight, groups = [], bars = [];
  const place = (n, x, y, w, h) => {
    if (n.tabs) { groups.push({ n, x, y, w, h, z: 1 }); return; }
    const list = shown(n), row = !!n.row, all = list.reduce((a, k) => a + size(k), 0), room = (row ? w : h) - state.gap * (list.length - 1);
    let at = row ? x : y;
    list.forEach((k, i) => {
      const part = room * size(k) / all;
      if (row) place(k, at, y, part, h); else place(k, x, at, w, part);
      at += part;
      if (i < list.length - 1) bars.push({ row, a: k, b: list[i + 1], each: all / room, x: row ? at : x, y: row ? y : at, w: row ? state.gap : w, h: row ? h : state.gap });
      at += state.gap;
    });
  };
  if (full()) {         // one view is the whole page, with the tabs that are beside it
    const home = homeOf(full()) ?? { tabs: [full()] };
    home.open = full();
    groups.push({ n: home, x: 0, y: 0, w: W, h: H, z: 1 });
  } else if (state.small) {   // a phone: everything is a tab
    const names = everywhere().flatMap(shown);
    if (names.length) groups.push({ n: { tabs: names, open: [state.front, state.layout.fill].find(t => names.includes(t)) ?? names.find(t => leaves(state.first.docked).at(-1)?.tabs.includes(t)) ?? names[0] }, x: 0, y: 0, w: W, h: H, z: 1 });
  } else {
    if (state.layout.docked && shown(state.layout.docked).length) place(state.layout.docked, 0, 0, W, H);
    const last = state.layout.windows.findLast(n => shown(n).length && !n.minimized);
    state.layout.windows.forEach((n, i) => {
      if (!shown(n).length || n.minimized) return;
      const w = Math.min(W, Math.max(160, (n.width ?? 45) / 100 * W)), h = Math.min(H, Math.max(LEAST, (n.height ?? 55) / 100 * H));
      groups.push({ n, w, h, x: Math.max(0, Math.min(W - w, (n.left ?? 25) / 100 * W)), y: Math.max(0, Math.min(H - h, (n.top ?? 20) / 100 * H)), z: 10 + 3 * i, window: true, front: n === last });
    });
  }
  return { groups, bars };
}
export function part(where) {                                // a half or a quarter of the stage as a place for a window: "left", "top right"
  const W = stage.clientWidth, H = stage.clientHeight, w = (W - state.gap) / 2, h = (H - state.gap) / 2;
  return { x: where.includes("right") ? w + state.gap : 0, y: where.includes("bottom") ? h + state.gap : 0, w, h: /top|bottom/.test(where) ? h : H };
}
export function tile() {                                     // the windows side by side in rows, with the gap between them. They stay windows
  delete state.layout.fill;
  const W = stage.clientWidth, H = stage.clientHeight, list = arrange().groups.filter(g => g.window).sort((a, b) => a.y - b.y);
  const across = Math.ceil(Math.sqrt(list.length)), down = Math.ceil(list.length / across), h = (H - state.gap * (down - 1)) / down;
  for (let r = 0; r < down; r++) {
    const row = list.slice(r * across, (r + 1) * across).sort((a, b) => a.x - b.x), w = (W - state.gap * (row.length - 1)) / row.length;
    row.forEach((g, i) => setPlace(g.n, { x: i * (w + state.gap), y: r * (h + state.gap), w, h }));
  }
  save(true);
}
export function grid() {                                     // every open view in a cell of its own
  const names = everywhere().flatMap(shown), across = Math.ceil(Math.sqrt(names.length));
  for (const n of everywhere()) n.tabs = n.tabs.filter(t => !names.includes(t));
  const rows = [];
  while (names.length) rows.push({ row: names.splice(0, across).map(t => ({ tabs: [t] })) });
  const rest = leaves(state.layout.docked).filter(n => n.tabs.length);    // views that are not ready keep a place
  state.layout.docked = { column: rows };
  for (const n of rest) dock(n, "right");
  tidy(); delete state.layout.fill; save(true);
}

const percent = (v, all) => Math.round(v / all * 1000) / 10;
export const setPlace = (n, r) => Object.assign(n, { left: percent(r.x, stage.clientWidth), top: percent(r.y, stage.clientHeight), width: percent(r.w, stage.clientWidth), height: percent(r.h, stage.clientHeight) });
export const oldPlace = ({ left, top, width, height }) => ({ left, top, width, height });
