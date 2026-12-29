// ---- the launcher ----

import { $, closeMenu, el, icon, mac, recoveryItems, state } from "./common.js";
import { drag } from "./drag.js";
import { arrangements } from "./menus.js";
import { resetAll, undo, unreset, views } from "./sync.js";
import { homeOf, show } from "./tree.js";
import { frames } from "./views.js";

// The user types a part of a name and presses Enter: the views first, then what can be done with the page.
export const launcher = $("#launcher");
const ask = $("#ask"), results = $("#results");
let rows = [], at = 0;
export let pulse = null;       // the view that the launcher went to, for a moment
export function go(name) {                                   // to a view, opened if it was not
  state.front = state.current = pulse = name; show(name);
  setTimeout(() => { if (state.current === name) frames.get(name)?.focus(); }, 320);       // when it is drawn, so that typing goes there
  setTimeout(() => { if (pulse === name) pulse = null; }, 1000);
}
function entries() {
  const where = v => { const n = homeOf(v.name); return v.problem || (!n ? "" : n.minimized ? "Minimized" : v.name === state.current ? "You are here" : "Open"); };
  return [
    ...views.map(v => ({ head: "Views", icon: v.problem ? "alert" : "views", text: v.title, note: where(v), act: v.problem ? null : () => go(v.name) })),
    ...arrangements().filter(i => i && !i[3]?.disabled).map(([icon, text, act, , keys]) => ({ head: "Actions", icon, text, act, note: keys && (mac ? "⌃⌥" : "Alt+Shift+") + keys })),
    undo ? { head: "Actions", icon: "back", text: "Undo the reset", act: unreset, note: "Puts back what Reset moved aside" }
      : { head: "Actions", icon: "reset", text: "Reset the layout and look", act: resetAll, note: "The first windows come back. Nothing is deleted" },
    ...recoveryItems().map(([icon, text, act, note]) => ({ head: "Actions", icon, text, act, note })),
  ];
}
function fill() {                                     // what fits the words that are typed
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
  if (!rows.length) results.append(el("div", "none", { textContent: `Nothing is called “${ask.value.trim()}”.` }));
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
  launcher.close(); rows[i].act();
}
export function launch() {
  if (launcher.open) return launcher.close();
  if (!state.layout || drag) return;
  closeMenu(); ask.value = ""; fill(); launcher.showModal();
}
ask.oninput = fill;
ask.onkeydown = e => {
  const step = { ArrowDown: 1, ArrowUp: -1 }[e.key], can = rows.map((r, i) => r.act ? i : -1).filter(i => i >= 0);
  if (e.key === "Enter") { e.preventDefault(); run(at); }
  if (!step || !can.length) return;
  e.preventDefault();
  light(can.at((can.indexOf(at) + step) % can.length));
};
launcher.onclick = e => { if (e.target === launcher) launcher.close(); };       // a click beside it
$("#find").onclick = $("#first").onclick = launch;
$("#find kbd").textContent = mac ? "⌘K" : "Ctrl K";
