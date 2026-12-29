// This page is only the window system. It knows nothing about what is in the windows: those are the views of apps, each in an iframe. The layout is a tree:
//   docked:  {row: [...]}, {column: [...]} or {tabs: [names], open: name}, each with a size compared to the ones beside it
//   windows: [{tabs, open, left, top, width, height}], in percent, the last one is in front. One with minimized: true is only a button in the bar on top
//   closed:  names of views that do not open by themselves
//   fill:    the name of a view that is the whole page, without tabs and without the bar on top
// A file with a mistake in it changes nothing. /home/agent/style.css is added to this page, if there is one.
// The tokens that it sets in a :root rule are also sent to the views, so that one file restyles everything.

const stage = $("#stage");
const LEAST = 90;       // pixels: the least that a view is wide or high
let GAP = 8;            // --gap in the style

// What the page knows now. The files after this one use it too
let views = [], layout = null, version = null;      // what /api/views said last. version is of the layout file
let first = null;       // the layout that novum starts with
let groups = [], frames = new Map();                // what is drawn: the windows and docked parts, and the iframe of each view
let big = null;         // the view that fills the page for now
let front = null;       // the view that a phone shows
let small = false;      // if this is a phone
let current = null;     // the view that the user is in. The keys are for this one
let pulse = null;       // the view that the launcher went to, for a moment
let drag = null;        // what is being moved

const label = name => views.find(v => v.name === name)?.title ?? name;
const ready = name => views.find(v => v.name === name && !v.problem);
const kids = n => n.row || n.column;
const shown = n => n.tabs ? n.tabs.filter(ready) : kids(n).filter(k => shown(k).length);
const openTab = n => { const s = shown(n); return s.includes(n.open) ? n.open : s[0]; };
const leaves = n => !n ? [] : n.tabs ? [n] : kids(n).flatMap(leaves);
const everywhere = () => [...leaves(layout.docked), ...layout.windows];
const homeOf = name => everywhere().find(n => n.tabs.includes(name));
const parentOf = (n, at = layout.docked) => !at || at.tabs ? null : kids(at).includes(n) ? at : kids(at).map(k => parentOf(n, k)).find(Boolean) || null;
const size = n => n.size ?? 1;

function take(names) {
  for (const n of everywhere()) n.tabs = n.tabs.filter(t => !names.includes(t));
  layout.closed = layout.closed.filter(t => !names.includes(t));
}
function tidy(n = layout.docked, top = true) {        // drop what is empty, and rows and columns of one
  if (n && !n.tabs) {
    const key = n.row ? "row" : "column";
    n[key] = n[key].map(k => tidy(k, false)).filter(Boolean);
    if (n[key].length < 2) n = n[key].length ? Object.assign(n[key][0], { size: size(n) }) : null;
  } else if (n && !n.tabs.length) n = null;
  if (top) { layout.docked = n; layout.windows = layout.windows.filter(w => w.tabs.length); }
  return n;
}
function dock(group, side, beside) {                  // next to another part, or at a side of the whole page
  const key = side === "left" || side === "right" ? "row" : "column", first = side === "left" || side === "top";
  const target = beside || layout.docked;
  if (!target) { layout.docked = group; return; }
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
    if (!up) layout.docked = both; else { const list = kids(up); list[list.indexOf(target)] = both; }
  }
}
// Puts views somewhere else. {into, before} is with the tabs of the group that has the view into, before one of them or after the last.
// {side, beside} is at a side of the group that has the view beside, or of the whole page if there is none.
function drop(to, names, open) {
  const home = homeOf(to.into ?? to.beside);
  let before = to.before;
  while (before && names.includes(before)) before = home.tabs[home.tabs.indexOf(before) + 1];
  take(names); tidy();
  if (to.side) dock({ tabs: names, open }, to.side, home);
  else { home.tabs.splice(before ? home.tabs.indexOf(before) : home.tabs.length, 0, ...names); home.open = open; raise(home); }
  tidy();
}
function arrive(name) {                               // where a view goes that has no place yet
  if (leaves(first.docked)[0]?.tabs.includes(name)) return dock({ tabs: [name] }, "left");
  const last = layout.docked?.row?.at(-1);
  if (last?.tabs && !last.tabs.some(t => leaves(first.docked).some(n => n.tabs.includes(t)))) { last.tabs.push(name); last.open = name; return; }
  const group = { tabs: [name] };
  dock(group, "right");
  const list = layout.docked.row;
  if (list) group.size = Math.max(...list.filter(k => k !== group).map(size));
}
const was = new Map();   // where the views were that the user closed, the last one last
function remember(name) {                             // before a view is closed
  const n = homeOf(name), up = parentOf(n), list = up ? shown(up) : [], at = list.indexOf(n), other = list[at ? at - 1 : 1];
  was.delete(name);
  if (shown(n).length > 1) was.set(name, { mate: shown(n).find(t => t !== name), before: n.tabs[n.tabs.indexOf(name) + 1] });
  else if (layout.windows.includes(n)) was.set(name, { place: oldPlace(n) });
  else if (other) was.set(name, { other, side: up.row ? (at ? "right" : "left") : (at ? "bottom" : "top"), sizes: [size(n), size(other)] });
}
function back(name) {                                 // puts a closed view where it was, if that place is still there
  const w = was.get(name);
  was.delete(name);
  if (w?.mate && homeOf(w.mate)) drop({ into: w.mate, before: w.before }, [name], name);
  else if (w?.place) { take([name]); layout.windows.push({ tabs: [name], ...w.place }); }
  else if (w?.other && (w.other === layout.docked || parentOf(w.other))) {
    const group = { tabs: [name] };
    take([name]); dock(group, w.side, w.other);
    [group.size, w.other.size] = w.sizes;
  } else return false;
  return true;
}
function show(name) {
  if (!ready(name)) return;
  const old = JSON.stringify(layout);
  let n = homeOf(name);
  if (!n) { if (!back(name)) { take([name]); arrive(name); } n = homeOf(name); }
  delete n.minimized;
  n.open = name;
  raise(n);
  if (big && !n.tabs.includes(big)) big = null;
  if (layout.fill) layout.fill = name;
  if (old !== JSON.stringify(layout)) save(true); else morph();
}
function raise(n) {
  const i = layout.windows.indexOf(n);
  if (i < 0 || i === layout.windows.length - 1) return false;
  layout.windows.push(...layout.windows.splice(i, 1));
  return true;
}
function fold(n, away) {                              // a window becomes a button in the bar on top, or comes back
  if (away) n.minimized = true; else { delete n.minimized; raise(n); }
  save(true);
}
function part(where) {                                // a half or a quarter of the stage as a place for a window: "left", "top right"
  const W = stage.clientWidth, H = stage.clientHeight, w = (W - GAP) / 2, h = (H - GAP) / 2;
  return { x: where.includes("right") ? w + GAP : 0, y: where.includes("bottom") ? h + GAP : 0, w, h: /top|bottom/.test(where) ? h : H };
}
function tile() {                                     // the windows side by side in rows, with the gap between them. They stay windows
  big = null;
  const W = stage.clientWidth, H = stage.clientHeight, list = arrange().groups.filter(g => g.window).sort((a, b) => a.y - b.y);
  const across = Math.ceil(Math.sqrt(list.length)), down = Math.ceil(list.length / across), h = (H - GAP * (down - 1)) / down;
  for (let r = 0; r < down; r++) {
    const row = list.slice(r * across, (r + 1) * across).sort((a, b) => a.x - b.x), w = (W - GAP * (row.length - 1)) / row.length;
    row.forEach((g, i) => setPlace(g.n, { x: i * (w + GAP), y: r * (h + GAP), w, h }));
  }
  save(true);
}
function grid() {                                     // every open view in a cell of its own
  const names = everywhere().flatMap(shown), across = Math.ceil(Math.sqrt(names.length));
  for (const n of everywhere()) n.tabs = n.tabs.filter(t => !names.includes(t));
  const rows = [];
  while (names.length) rows.push({ row: names.splice(0, across).map(t => ({ tabs: [t] })) });
  const rest = leaves(layout.docked).filter(n => n.tabs.length);    // views that are not ready keep a place
  layout.docked = { column: rows };
  for (const n of rest) dock(n, "right");
  tidy(); big = null; save(true);
}

const percent = (v, all) => Math.round(v / all * 1000) / 10;
const setPlace = (n, r) => Object.assign(n, { left: percent(r.x, stage.clientWidth), top: percent(r.y, stage.clientHeight), width: percent(r.w, stage.clientWidth), height: percent(r.h, stage.clientHeight) });
const oldPlace = ({ left, top, width, height }) => ({ left, top, width, height });
