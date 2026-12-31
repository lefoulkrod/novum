// ---- how it looks: the user picks a look, and light or dark ----

import { $, closeMenu, el, icon, stage, state } from "./common.js";
import { currentLook, ownColors, pickLook, setScheme } from "./sync.js";
import { frames } from "./views.js";

// It covers the page. The user opens it from the command center, and a view with novum.looks().
const box = $("#looks");
export const picking = () => !box.hidden;
const make = (tag, cls, props, ...inside) => { const e = el(tag, cls, props); e.append(...inside.filter(Boolean)); return e; };
const draw = name => { const s = document.createElement("span"); s.innerHTML = icon(name); return s.firstChild; };

function close() {
  box.hidden = true; box.replaceChildren();
  $("header").inert = stage.inert = false;
  frames.get(state.current)?.focus();
}
addEventListener("keydown", e => { if (e.key === "Escape" && picking() && $("#menu").hidden) { e.preventDefault(); close(); } });
const SCHEMES = [["Light", "light", "light"], ["Dark", "dark", "dark"], ["Automatic", null, "light dark"]];
function choice(group, value, on, act, ...inside) {   // a radio button, so that the arrow keys work
  return make("label", "", {}, make("input", "", { type: "radio", name: group, value: value ?? "", checked: on, onchange: act }), ...inside);
}
function sample(css) {                                // novum in small, with the tokens of a look
  const all = make("span", "sample", { ariaHidden: true }), sheet = new CSSStyleSheet();
  sheet.replaceSync(css);
  for (const rule of sheet.cssRules) if (rule.selectorText === ":root") for (const p of rule.style) if (p.startsWith("--")) all.style.setProperty(p, rule.style.getPropertyValue(p));
  all.append(make("span", "top", {}, draw("logo"), make("i")), make("span", "past", {}, make("i", "on"), make("i"), make("i", "short")),
    make("span", "chat", {}, make("i", "title"), make("i"), make("i", "short"), make("i", "act"), make("span", "box", {}, make("i"))));
  return all;
}
export async function openLooks() {
  if (picking()) return;
  closeMenu();
  $("header").inert = stage.inert = true;             // the keys do not go to what is behind it
  const list = make("div", "looks", { role: "radiogroup", ariaLabel: "Looks" }, make("span", "waiting", { role: "status" }, make("span", "spin"), "Asking for the looks")), now = getComputedStyle(document.documentElement).colorScheme;
  const schemes = make("div", "schemes", { role: "radiogroup", ariaLabel: "Light or dark" }, ...SCHEMES.map(([text, value, is]) => choice("scheme", value, now === is, () => setScheme(value), make("span", "", {}, text))));
  const done = make("button", "primary", { type: "button", onclick: async () => { if (!currentLook.picked) await pickLook(currentLook.name); close(); } }, "Done");
  const main = make("main", "", {}, make("h1", "", { textContent: "Pick a look" }), make("p", "note", { textContent: ownColors() ? "Your agent set some colors itself, and those stay. Ask it to take them out if a look does not fit." : "Your agent can change any of it later, or make you a new one. Just ask." }), schemes, list, done);
  box.replaceChildren(main); box.hidden = false;
  done.focus();
  const all = await fetch("/api/looks", { signal: AbortSignal.timeout(10000) }).then(r => r.json()).catch(() => null);
  if (!main.isConnected) return;
  list.replaceChildren(...all ? all.map(l => choice("look", l.id, l.id === currentLook.name, () => pickLook(l.id), sample(l.css), make("b", "", { textContent: l.name })))
    : [make("p", "wrong", { role: "alert", textContent: "This page is not connected right now. Try again." })]);
}
