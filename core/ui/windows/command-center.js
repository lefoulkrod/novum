// ---- the command center ----

import { $, closeMenu, el, icon, mac, popup, secretsAt, state } from "./common.js";
import { drag } from "./drag.js";
import { openLooks, picking } from "./looks.js";
import { arrangements } from "./menus.js";
import { drawn } from "./place.js";
import { add, enter, left, pin, remove, rename, wants } from "./spaces.js";
import { offer, resetAll, setScheme, undo, useBuiltIn, versions } from "./sync.js";
import { has, homeOf, label, others, shown } from "./tree.js";
import { go } from "./views.js";

// The user types a part of a name and presses Enter: the views first, then what can be done with the page.
export const commandCenter = $("#command-center");
const ask = $("#ask"), results = $("#results");
let rows = [], at = 0;
let beside = null;      // the view that the picked one gets a tab beside, if the command center was opened by the + there
let naming = null;      // {what, use}: the field is for a name now, and use gets it
// The secrets container serves the Secrets window, 11 ports above this one. It is a window of the browser and never a part of this page, because any view here can take the focus
// at any time, and with it what the user types.
const openSecrets = () => { open(secretsAt(), "_blank", "noopener,width=560,height=760"); };
$("#secrets").onclick = openSecrets;
function spaceActions(s) {
  return [
    ["plus", "New space", () => name("Name the new space", "", add)],
    ...state.page.spaces.length < 2 ? [] : [["pin", s.pinned ? `Unpin ${s.name}` : `Pin ${s.name} to the bar on top`, () => pin(s)], ["pen", `Rename ${s.name}`, () => name(`Rename ${s.name}`, s.name, to => rename(s, to))], ["close", `Remove ${s.name}`, () => offer(`Undo: remove ${s.name}`, remove(s))]],
  ];
}
export function chooseSpace(from, s) { const r = from.getBoundingClientRect(); popup(r.left, r.bottom + 4, spaceActions(s).slice(1), from); }
function entries() {
  if (naming) return ask.value.trim() ? [{ head: naming.what, icon: "check", text: ask.value.trim(), act: () => naming.use(ask.value.trim()) }] : [];
  if (beside) {
    const here = drawn.groups.map(g => shown(g.n)).find(names => names.includes(beside)) ?? [];      // on a phone that is every open view
    return state.views.filter(v => !here.includes(v.name)).map(v => ({ head: `Open beside ${label(beside)}`, icon: v.problem ? "alert" : "views", text: v.title, note: v.problem || (homeOf(v.name) ? "Moves here" : ""), act: v.problem ? null : () => go(v.name, beside) }));
  }
  const where = v => { const n = homeOf(v.name); return v.problem || (!n ? others().filter(s => has(s, v.name)).map(s => "In " + s.name)[0] ?? "" : n.minimized ? "Minimized" : v.name === state.current ? "You are here" : "Open"); };
  const scheme = getComputedStyle(document.documentElement).colorScheme;
  const look = (text, value, is, note) => ({ head: "Look", icon: "scheme", text, act: () => setScheme(value), note: scheme === is ? "Now" : note });
  const [make, ...change] = spaceActions(state.layout).map(([icon, text, act]) => ({ head: "Actions", icon, text, act }));
  const all = state.page.spaces, keyed = keys => (mac ? "⌃⌥" : "Alt+Shift+") + keys;
  return [
    ...(all.length > 1 ? all : []).map((s, i) => ({ head: "Spaces", icon: "space", text: s.name, act: () => enter(s), here: s === state.layout, space: s, note: s === state.layout ? "You are here" : wants(s) ? `${label(wants(s))} needs you` : i < 9 ? keyed(i + 1) : "" })),
    ...all.length > 1 ? [{ ...make, head: "Spaces" }] : [],
    ...state.views.map(v => ({ head: "Views", icon: v.problem ? "alert" : "views", text: v.title, note: where(v), act: v.problem ? null : () => go(v.name) })),
    { head: "Look", icon: "views", text: "Pick a look", act: openLooks, note: "Colors for the page and every view" },      // before the reset, so that who types "look" does not get that
    look("Light", "light", "light"), look("Dark", "dark", "dark"), look("Automatic: light or dark", null, "light dark", "As your screen is"),
    ...arrangements().filter(i => i && !i[3]?.disabled).map(([icon, text, act, , keys]) => ({ head: "Actions", icon, text, act, note: keys && keyed(keys) })),
    ...all.length > 1 ? change : [make],
    { head: "Actions", icon: "key", text: "Secrets", act: openSecrets, note: "Add or remove what your agent can use" },
    undo ? { head: "Actions", icon: "back", text: undo.text, act: undo.act }
      : { head: "Actions", icon: "reset", text: "Reset the layout and look", act: resetAll, note: "The first windows come back. Nothing is deleted" },
    ...!versions() ? [] : [state.versions.off ? { head: "Actions", icon: "back", text: `Use your agent's ${versions()} again`, act: () => useBuiltIn(false), note: "The built-in ones run now" }
      : { head: "Actions", icon: "reset", text: `Use the built-in ${versions()}`, act: () => useBuiltIn(true), note: "Your agent's are kept" }],
  ];
}
function find() {                                     // what fits the words that are typed
  const words = ask.value.toLowerCase().split(/\s+/).filter(Boolean), cut = !naming && words.length && RegExp(`(${words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "i");
  let head = null;
  rows = entries().filter(r => naming || words.every(w => r.text.toLowerCase().includes(w)));
  at = Math.max(0, !words.length && left ? rows.findIndex(r => r.space?.name === left) : -1);        // so that Enter alone goes back to the last space
  if (!at) at = Math.max(0, rows.findIndex(r => r.act && !r.here));
  results.replaceChildren();
  rows.forEach((r, i) => {
    if (r.head !== head) results.append(el("div", "head", { textContent: head = r.head }));
    const row = el("div", "row" + (r.act ? "" : " problem"), { id: "found-" + i, role: "option", innerHTML: icon(r.icon), onclick: () => run(i), onpointermove: () => { if (i !== at && r.act) light(i); } });
    const name = el("span", "name");
    name.append(...(cut ? r.text.split(cut) : [r.text]).map((t, k) => k % 2 ? el("mark", "", { textContent: t }) : t));       // the typed parts are bold
    row.append(name, el("span", "note", { textContent: r.note || "" }));
    if (r.space) {
      const b = el("button", "pin" + (r.space.pinned ? " on" : ""), { innerHTML: icon("pin"), tabIndex: -1, title: r.space.pinned ? "Unpin" : "Pin to the bar on top", onclick: e => { e.stopPropagation(); pin(r.space); find(); ask.focus(); } });
      row.append(b);
    }
    results.append(row);
  });
  if (!rows.length) results.append(el("div", "none", { textContent: naming ? "Type a name and press Enter." : words.length ? `Nothing is called “${ask.value.trim()}”.` : "Every view is here already." }));
  light(at);
}
function light(i) {
  at = i;
  [...results.querySelectorAll(".row")].forEach((row, k) => row.setAttribute("aria-selected", k === i));
  ask.setAttribute("aria-activedescendant", rows[i] ? "found-" + i : "");
  results.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" });
}
function run(i) {
  if (!rows[i]?.act) return;
  const { act } = rows[i];
  commandCenter.close(); act();
}
export function launch(mate = null) {
  if (commandCenter.open) return commandCenter.close();
  if (!state.layout || drag || picking()) return;
  beside = mate; naming = null;
  ask.placeholder = ask.ariaLabel = "Search";
  closeMenu(); ask.value = ""; find(); commandCenter.showModal();
}
export function name(what, old, use) {                // asks for a name, such as of a space
  launch(); naming = { what, use };
  ask.placeholder = ask.ariaLabel = what; ask.value = old; ask.select(); find();
}
ask.oninput = find;
ask.onkeydown = e => {
  const step = { ArrowDown: 1, ArrowUp: -1 }[e.key], can = rows.map((r, i) => r.act ? i : -1).filter(i => i >= 0);
  if (e.key === "Enter") { e.preventDefault(); run(at); }
  if (!step || !can.length) return;
  e.preventDefault();
  light(can.at((can.indexOf(at) + step) % can.length));
};
commandCenter.onclick = e => { if (e.target === commandCenter) commandCenter.close(); };       // a click beside it
$("#find").onclick = $("#first").onclick = () => launch();
$("#find kbd").textContent = mac ? "⌘K" : "Ctrl K";
