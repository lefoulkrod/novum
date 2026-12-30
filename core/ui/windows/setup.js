// ---- setup: where the models come from ----

import { $, closeMenu, el, icon, post, recovery, secretsAt, stage } from "./common.js";
import { go } from "./command-center.js";
import { currentLook, ownColors, pickLook, refresh, setScheme } from "./sync.js";
import { tell } from "./views.js";

// It covers the page while there is no model to start with, so it is the first thing in a new novum. After that the user opens it to add a provider or change one.
// Each provider is a program that says itself what it needs. A key never comes here: the user types it in the Secrets window, and this only asks if it is there.
const box = $("#setup");
let needed = false;     // if there is no model yet
let turn = 0;           // another number for each screen, so that an answer that comes too late is dropped
let secrets = null;     // the Secrets window that was opened from here

let leave = null;       // what Escape does

export const settingUp = () => !box.hidden;
export function setup(missing) {                      // from sync.js, each time that the page is told what is new
  const before = needed;
  needed = missing;
  if (missing && !before && box.hidden) pick();
  else if (before && !missing && !box.hidden && box.dataset.first) close();        // it was done in another tab
}
export function openSetup() { if (box.hidden) pick(); }
addEventListener("keydown", e => { if (e.key === "Escape" && !box.hidden && $("#menu").hidden) { e.preventDefault(); leave?.(); } });
function close() {
  turn++;
  box.hidden = true; box.replaceChildren(); delete box.dataset.first;
  $("header").inert = stage.inert = false;
}

const ask = (path, wait = 60000) => fetch("/api/providers" + path, { signal: AbortSignal.timeout(wait) }).then(r => r.json());
const make = (tag, cls, props, ...inside) => { const e = el(tag, cls, props); e.append(...inside.filter(Boolean)); return e; };
const draw = name => { const s = document.createElement("span"); s.innerHTML = icon(name); return s.firstChild; };
const button = (text, onclick, cls = "", more) => make("button", cls, { type: "button", onclick, ...more }, text);
const small = text => make("span", "note", {}, text);
const spin = text => make("span", "waiting", { role: "status" }, make("span", "spin"), text);
const good = text => make("span", "good", { role: "status" }, draw("check"), text);

function screen(back, title, ...inside) {             // a new one in the place of the last. Gives a function that says if it is still there
  const mine = ++turn, there = () => mine === turn;
  closeMenu();
  $("header").inert = stage.inert = true;             // the keys do not go to what is behind it
  box.hidden = false;
  if (needed) box.dataset.first = 1;
  const head = make("div", "head", {}, back && button(draw("previous"), back, "quiet back", { ariaLabel: "Back" }), make("h1", "", { textContent: title }));
  const main = make("main", "", {}, title && head, ...inside);
  box.replaceChildren(main, !needed || recovery.on ? button(draw("close"), close, "quiet close", { ariaLabel: "Close", title: "Close" }) : "");
  leave = back ?? (needed && !recovery.on ? null : close);
  return there;
}
function wrong(text, title = "") {                    // the first line says it in plain words, and the rest is what the service said
  const [first, ...rest] = text.split("\n");
  return make("div", "wrong", { role: "alert" }, make("b", "", { textContent: title || first }), (title ? text : rest.join("\n")) && make("span", "", { textContent: title ? text : rest.join("\n") }));
}

// ---- which provider ----

async function pick() {
  const list = make("div", "providers"), hello = make("div", "hello", {}, needed && draw("logo"),
    make("h1", "", { textContent: needed ? "Welcome to Novum" : "Model providers" }),
    make("p", "note", { textContent: needed ? "Your agent needs an AI model. Who should it come from?" : "Add one, or change one you have." }));
  const there = screen(null, "", hello, list);
  box.tabIndex = -1; box.focus();
  let all;
  while (!all) {
    all = await ask("").catch(() => null);
    if (!there()) return;
    if (!all) { list.replaceChildren(spin("Novum is not answering. Trying again.")); await new Promise(r => setTimeout(r, 1000)); }
  }
  list.replaceChildren(...all.map(p => button(make("span", "what", {}, make("b", "", { textContent: p.name }), p.about && small(p.about)), () => p.ready ? models(p) : connect(p))));
  all.forEach((p, i) => p.ready && list.children[i].append(good("Ready")));
}
const connect = (p, replace) => (p.address ? address : key)(p, replace);

// ---- its key, or its address ----

// Opens the Secrets window for the key, and shows that it waits. done() is called when the key is there. With replace there is one already, so it is when the window is closed.
function keyWaiter(p, there, place, first, replace, done) {
  let waits = false, needs = p.key;
  const start = () => {
    secrets?.close();
    secrets = open(secretsAt({ name: needs.name, host: needs.host, header: needs.header }), "_blank", "width=520,height=560");
    const again = button("Open again", start);
    place.replaceChildren(spin("Waiting for the key"), again);
    again.focus();
    if (!waits) { waits = true; look(); }
  };
  const look = async () => {
    while (there()) {
      await new Promise(r => setTimeout(r, 1000));
      const now = await ask(`/${encodeURIComponent(p.id)}?` + new URLSearchParams({ address: p.address ? place.dataset.address : "" })).catch(() => null);
      if (!there()) return;
      if (now?.key.saved && (!replace || !secrets || secrets.closed)) { place.replaceChildren(good("Key saved")); waits = false; return done(now); }
    }
  };
  place.replaceChildren(first(start));
  return { start, needs: k => { needs = k; } };
}

function key(p, replace) {
  const place = make("span", "do"), page = p.key.page && URL.parse(p.key.page);
  const there = screen(pick, `Connect ${p.name}`, make("ol", "steps", {},
    page?.protocol === "https:" && make("li", "", {}, make("span", "what", {}, make("b", "", {}, "Get a key"), small(`Sign in at ${p.name} and make one for Novum.`)),
      make("a", "link", { href: page.href, target: "_blank", rel: "noopener" }, page.host, draw("out"))),
    make("li", "", {}, make("span", "what", {}, make("b", "", {}, "Add it to Secrets"), small("Your agent can use it, but never sees it.")), place)));
  const waiter = keyWaiter(p, there, place, start => button(replace ? "Replace key" : "Add key", start, "primary"), replace, now => setTimeout(() => there() && models(now), 900));
  if (replace) waiter.start();
  $("#setup .steps button").focus();
}

function address(p, replace) {
  const field = make("input", "mono", { id: "address", value: p.address.now ?? "", placeholder: p.address.example ?? "", spellcheck: false, autocomplete: "off" });
  const said = make("div"), save = button("Connect", null, "primary", { type: "submit" }), place = make("span", "do");
  const form = make("form", "", {}, make("div", "field", {}, make("label", "", { htmlFor: "address", textContent: "Address" }), field, p.address.about && small(p.address.about)), said, make("div", "foot", {}, save, place));
  const there = screen(pick, p.id === "other" ? "Connect something else" : `Connect ${p.name}`, form);
  let waiter = null;
  const secure = () => { const url = URL.parse(field.value.trim()); return url?.protocol === "https:" && url.host.includes(".") ? url : null; };
  const offer = () => {                               // only what goes to an https address passes the secrets container, which puts the key in
    const url = secure();
    place.dataset.address = field.value.trim();
    if (!url) { place.replaceChildren(); waiter = null; return; }
    waiter ??= keyWaiter(p, there, place, start => button(replace ? "Replace key" : "Add a key, if it needs one", start, "quiet"), replace, () => { waiter = null; });
    waiter.needs({ ...p.key, host: url.host });
  };
  field.oninput = () => { said.replaceChildren(); offer(); };
  form.onsubmit = async e => {
    e.preventDefault();
    if (!field.value.trim()) return field.focus();
    save.disabled = true; save.textContent = "Connecting…"; said.replaceChildren();
    const r = await post(`/api/providers/${encodeURIComponent(p.id)}/connect`, { address: field.value.trim() }).then(r => r.json()).catch(() => ({ problem: "Novum is not answering. Try again." }));
    if (!there()) return;
    if (!r.problem) return models({ ...p, ready: true, address: { ...p.address, now: field.value.trim() } });
    save.disabled = false; save.textContent = "Connect"; said.replaceChildren(wrong(r.problem));
  };
  offer();
  field.focus();
}

// ---- which model, and a test of it ----

async function models(p) {
  const find = make("input", "", { ariaLabel: "Search models", placeholder: "Search models", spellcheck: false, autocomplete: "off", disabled: true });
  const list = make("div", "list", {}, spin("Asking for the models")), said = make("div"), text = make("span", "note grow", { role: "status" }), change = make("span", "do"), start = button("Start", null, "primary", { disabled: true });
  const there = screen(() => p.ready ? pick() : connect(p), `Pick a model from ${p.name}`,
    make("div", "models", {}, make("label", "find", {}, draw("search"), find), list), said, make("div", "foot", {}, text, change, start));
  const rest = () => {
    text.textContent = "You can pick another in any chat.";
    change.replaceChildren(p.key?.saved ? button("Replace key", () => connect(p, true), "quiet") : p.address ? button("Change address", () => connect(p), "quiet") : "");
    start.textContent = "Start";
  };
  rest();
  let chosen = null;
  const got = await ask(`/${encodeURIComponent(p.id)}/models`).catch(() => ({ models: [], problem: "Novum is not answering. Try again." }));
  if (!there()) return;
  if (got.problem || !got.models.length) {
    list.replaceChildren(wrong(got.problem ?? "It has no models yet."));
    start.disabled = false; start.textContent = "Try again"; start.onclick = () => models(p); text.textContent = "";
    return;
  }
  const show = () => {
    const words = find.value.toLowerCase().split(/\s+/), found = got.models.filter(m => words.every(w => m.toLowerCase().includes(w)));
    list.replaceChildren(...found.map(m => {
      const on = m === chosen, b = button(make("span", "name", { textContent: m, title: m }), () => { chosen = m; said.replaceChildren(); rest(); start.disabled = false; show(); start.focus(); }, on ? "on" : "", { ariaPressed: on });
      if (on) b.append(draw("check"));
      return b;
    }));
    if (!found.length) list.append(make("p", "note", { textContent: "No model with that name." }));
  };
  find.disabled = false; find.placeholder = got.models.length === 1 ? "Search 1 model" : `Search ${got.models.length} models`; find.oninput = () => { show(); list.scrollTop = 0; };
  show(); find.focus();
  start.onclick = async () => {
    const mine = chosen;
    start.disabled = true; start.textContent = "Testing…"; text.textContent = `Sending a test message to ${mine}`; said.replaceChildren(); change.replaceChildren(); list.inert = find.disabled = true;
    const r = await post(`/api/providers/${encodeURIComponent(p.id)}/test`, { model: mine }).then(r => r.json()).catch(() => ({ problem: "Novum is not answering. Try again." }));
    if (!there()) return;
    if (!r.problem) return done();
    list.inert = find.disabled = false;
    rest(); start.disabled = false; start.textContent = "Try again"; text.textContent = "";
    said.replaceChildren(wrong(r.problem, "The test message failed."));
  };
}
async function done() {
  const first = needed;
  stage.querySelectorAll("iframe").forEach(f => tell(f, { look: true }));     // they know the model before the user sees them
  needed = false;                                     // before the page is told, so that this stays open for the last step
  await refresh();
  const start = () => { close(); go("Chat/chat"); };
  if (first && !currentLook.picked) return looks(async () => { await pickLook(currentLook.name); start(); });      // the last step, but not again when the model is lost later
  if (first) return start();
  if (!box.hidden) close();
}

// ---- how it looks ----

const SCHEMES = [["Light", "light", "light"], ["Dark", "dark", "dark"], ["Automatic", null, "light dark"]];
export const openLooks = () => { if (box.hidden) looks(close); };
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
async function looks(leave) {
  const list = make("div", "looks", { role: "radiogroup", ariaLabel: "Looks" }, spin("Asking for the looks")), now = getComputedStyle(document.documentElement).colorScheme;
  const schemes = make("div", "schemes", { role: "radiogroup", ariaLabel: "Light or dark" }, ...SCHEMES.map(([text, value, is]) => choice("scheme", value, now === is, () => setScheme(value), make("span", "", {}, text))));
  const there = screen(null, "", make("div", "hello", {}, make("h1", "", { textContent: "Pick a look" }), make("p", "note", { textContent: ownColors() ? "Your agent set some colors itself, and those stay. Ask it to take them out if a look does not fit." : "Your agent can change any of it later, or make you a new one. Just ask." })),
    schemes, list, make("div", "foot middle", {}, button("Done", leave, "primary")));
  $("#setup .primary").focus();
  const all = await fetch("/api/looks", { signal: AbortSignal.timeout(10000) }).then(r => r.json()).catch(() => null);
  if (!there()) return;
  if (!all) return list.replaceChildren(wrong("Novum is not answering. Try again."));
  list.replaceChildren(...all.map(l => choice("look", l.id, l.id === currentLook.name, () => pickLook(l.id), sample(l.css), make("b", "", { textContent: l.name }))));
}

recovery.also.push(() => box.hidden && ["sliders", "Model providers", openSetup]);       // in the menu of the recovery button
