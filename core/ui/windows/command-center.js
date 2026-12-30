// ---- the command center ----

import { $, closeMenu, el, icon, mac, recoveryItems, secretsAt, state } from "./common.js";
import { drag } from "./drag.js";
import { groups } from "./draw.js";
import { arrangements } from "./menus.js";
import { openLooks, openSetup, settingUp } from "./setup.js";
import { resetAll, setScheme, undo, unreset, views } from "./sync.js";
import { homeOf, join, label, show, shown } from "./tree.js";
import { frames } from "./views.js";

// The user types a part of a name and presses Enter: the views first, then what can be done with the page.
export const commandCenter = $("#command-center");
const ask = $("#ask"), results = $("#results");
let rows = [], at = 0;
let beside = null;      // the view that the picked one gets a tab beside, if the command center was opened by the + there
export let pulse = null;       // the view that the command center went to, for a moment
export function go(name, mate) {                      // to a view, opened if it was not, or as a tab beside mate
  state.front = state.current = pulse = name;
  if (mate) join(name, mate); else show(name);
  setTimeout(() => { if (state.current === name) frames.get(name)?.focus(); }, 320);       // when it is drawn, so that typing goes there
  setTimeout(() => { if (pulse === name) pulse = null; }, 1000);
}
// The secrets container serves the Secrets window, 11 ports above this one. It is a window of the browser and never a part of this page, because any view here can take the focus
// at any time, and with it what the user types.
const openSecrets = () => { open(secretsAt(), "_blank", "noopener,width=560,height=760"); };
$("#secrets").onclick = openSecrets;
function entries() {
  if (beside) {
    const here = groups.map(g => shown(g.n)).find(names => names.includes(beside)) ?? [];      // on a phone that is every open view
    return views.filter(v => !here.includes(v.name)).map(v => ({ head: `Open beside ${label(beside)}`, icon: v.problem ? "alert" : "views", text: v.title, note: v.problem || (homeOf(v.name) ? "Moves here" : ""), act: v.problem ? null : () => go(v.name, beside) }));
  }
  const where = v => { const n = homeOf(v.name); return v.problem || (!n ? "" : n.minimized ? "Minimized" : v.name === state.current ? "You are here" : "Open"); };
  const scheme = getComputedStyle(document.documentElement).colorScheme;
  const look = (text, value, is, note) => ({ head: "Look", icon: "scheme", text, act: () => setScheme(value), note: scheme === is ? "Now" : note });
  return [
    ...views.map(v => ({ head: "Views", icon: v.problem ? "alert" : "views", text: v.title, note: where(v), act: v.problem ? null : () => go(v.name) })),
    { head: "Look", icon: "views", text: "Pick a look", act: openLooks, note: "Colors for the page and every view" },      // before the reset, so that who types "look" does not get that
    look("Light", "light", "light"), look("Dark", "dark", "dark"), look("Automatic: light or dark", null, "light dark", "As your screen is"),
    ...arrangements().filter(i => i && !i[3]?.disabled).map(([icon, text, act, , keys]) => ({ head: "Actions", icon, text, act, note: keys && (mac ? "⌃⌥" : "Alt+Shift+") + keys })),
    { head: "Actions", icon: "sliders", text: "Model providers", act: () => openSetup(), note: "Connect one, or change it" },
    { head: "Actions", icon: "key", text: "Secrets", act: openSecrets, note: "Add or remove what your agent can use" },
    undo ? { head: "Actions", icon: "back", text: "Undo the reset", act: unreset, note: "Puts back what Reset moved aside" }
      : { head: "Actions", icon: "reset", text: "Reset the layout and look", act: resetAll, note: "The first windows come back. Nothing is deleted" },
    ...recoveryItems().map(([icon, text, act, note]) => ({ head: "Actions", icon, text, act, note })),
  ];
}
function find() {                                     // what fits the words that are typed
  const words = ask.value.toLowerCase().split(/\s+/).filter(Boolean), cut = words.length && RegExp(`(${words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "i");
  let head = null;
  rows = entries().filter(r => words.every(w => r.text.toLowerCase().includes(w)));
  at = Math.max(0, rows.findIndex(r => r.act));
  results.replaceChildren();
  rows.forEach((r, i) => {
    if (r.head !== head) results.append(el("div", "head", { textContent: head = r.head }));
    const row = el("div", "row" + (r.act ? "" : " problem"), { id: "found-" + i, role: "option", innerHTML: icon(r.icon), onclick: () => run(i), onpointermove: () => { if (i !== at && r.act) light(i); } });
    const name = el("span", "name");
    name.append(...(cut ? r.text.split(cut) : [r.text]).map((t, k) => k % 2 ? el("mark", "", { textContent: t }) : t));       // the typed parts are bold
    row.append(name, el("span", "note", { textContent: r.note || "" }));
    results.append(row);
  });
  if (!rows.length) results.append(el("div", "none", { textContent: words.length ? `Nothing is called “${ask.value.trim()}”.` : "Every view is here already." }));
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
  commandCenter.close(); rows[i].act();
}
export function launch(mate = null) {
  if (commandCenter.open) return commandCenter.close();
  if (!state.layout || drag || settingUp()) return;
  beside = mate;
  ask.placeholder = ask.ariaLabel = mate ? "Search views" : "Search views and actions";
  closeMenu(); ask.value = ""; find(); commandCenter.showModal();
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
