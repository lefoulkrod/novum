// Model providers: which one, its secret or its address, and which model. It is what a new novum shows first. After that the user opens it to add a provider or change one.
// Each provider is a program that says itself what it needs, and keeps what it is given. A secret never comes here: the user types it in the Secrets window, and this only
// asks if it is there. The program providers in this folder does all the rest, and says at its start how.

const main = document.querySelector("main");
const AWAY = "This page is not connected right now. Try again.";
let first = false;      // if no model is picked yet
let turn = 0;           // another number for each screen, so that an answer that comes too late is dropped
let leave = null;       // what Escape does

const ask = async (...args) => JSON.parse(await novum.run("providers", ...args));
const el = (tag, cls, props) => Object.assign(document.createElement(tag), { className: cls || "" }, props);
const make = (tag, cls, props, ...inside) => { const e = el(tag, cls, props); e.append(...inside.filter(Boolean)); return e; };
const draw = name => { const s = document.createElement("span"); s.innerHTML = `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`; return s.firstChild; };
const button = (text, onclick, cls = "", more) => make("button", cls, { type: "button", onclick, ...more }, text);
const small = text => make("span", "note", {}, text);
const spin = text => make("span", "waiting", { role: "status" }, make("span", "spin"), text);
const good = text => make("span", "good", { role: "status" }, draw("check"), text);

addEventListener("keydown", e => { if (e.key === "Escape" && leave) { e.preventDefault(); leave(); } });

function screen(back, title, ...inside) {             // a new one in the place of the last. Gives a function that says if it is still there
  const mine = ++turn;
  const head = back && make("div", "head", {}, button(draw("back"), back, "quiet back", { ariaLabel: "Back" }), make("h1", "", { textContent: title }));
  main.replaceChildren(...[head, ...inside].filter(Boolean));
  leave = back;
  return () => mine === turn;
}
function wrong(text, title = "") {                    // the first line says it in plain words, and the rest is what the service said
  const [plain, ...rest] = text.split("\n");
  return make("div", "wrong", { role: "alert" }, make("b", "", { textContent: title || plain }), (title ? text : rest.join("\n")) && make("span", "", { textContent: title ? text : rest.join("\n") }));
}

// ---- which provider ----

async function pick() {
  const list = make("div", "providers", {}, spin("Looking for providers")), hello = make("div", "hello");
  const there = screen(null, "", hello, list);
  const greet = () => hello.replaceChildren(...[first && draw("logo"), make("h1", "", { textContent: first ? "Welcome to Novum" : "Model providers" }),
    make("p", "note", { textContent: first ? "Your agent needs an AI model. Who should it come from?" : "Add one, or change one you have." })].filter(Boolean));
  let now;
  while (!now) {
    now = await ask("list").catch(() => null);
    if (!there()) return;
    if (!now) { list.replaceChildren(spin("Connecting")); await new Promise(r => setTimeout(r, 1000)); }
  }
  first = !now.picked;
  greet();
  list.replaceChildren(...now.providers.map(p => button(make("span", "what", {}, make("b", "", { textContent: p.name }), p.about && small(p.about)), () => p.ready ? models(p) : p.secret?.saved && !p.address ? models(p, true) : connect(p))));
  now.providers.forEach((p, i) => { if (p.ready) list.children[i].append(good("Ready")); });
  main.focus();
}
const connect = (p, replace) => (p.address ? address : secret)(p, replace);

// ---- its secret, or its address ----

// Opens the Secrets window, and shows that it waits. done() is called when the secret is there. With replace there is one already, so it is when a window is closed,
// which it does itself after it saved. There can be more than one, because a view cannot close the Secrets window.
function waiter(p, there, place, begin, replace, done) {
  let waits = false, host = p.secret.host;
  const opened = [];
  const start = () => {
    opened.push(novum.secrets({ name: p.secret.name, host, header: p.secret.header }));
    const again = button("Open again", start);
    place.replaceChildren(spin("Waiting for the key"), again);
    again.focus();
    if (!waits) { waits = true; wait(); }
  };
  const wait = async () => {
    while (there()) {
      await new Promise(r => setTimeout(r, 1000));
      const now = await ask("secret", host, p.secret.header).catch(() => null);
      if (!there()) return;
      if (now?.name && (!replace || opened.some(w => !w || w.closed))) { place.replaceChildren(good("Key saved")); waits = false; return done(now.name); }
    }
  };
  place.replaceChildren(begin(start));
  return { start, goesTo: h => { host = h; } };
}

function secret(p, replace) {
  const place = make("span", "do"), page = p.secret.page && URL.parse(p.secret.page);
  const there = screen(pick, `Connect ${p.name}`, make("ol", "steps", {},
    page?.protocol === "https:" && make("li", "", {}, make("span", "what", {}, make("b", "", {}, "Get a key"), small(`Sign in at ${p.name} and make one for Novum.`)),
      make("a", "link", { href: page.href, target: "_blank", rel: "noopener" }, page.host, draw("out"))),
    make("li", "", {}, make("span", "what", {}, make("b", "", {}, "Add it to Secrets"), small("Your agent can use it, but never sees it.")), place)));
  const wait = waiter(p, there, place, start => button(replace ? "Replace key" : "Add key", start, "primary"), replace,
    name => setTimeout(() => there() && models({ ...p, secret: { ...p.secret, name, saved: true } }, true), 900));
  if (replace) wait.start();
  main.querySelector(".steps button").focus();
}

function address(p, replace) {
  const field = make("input", "mono", { id: "address", value: p.address.now || p.address.usual || "", placeholder: p.address.example ?? "", spellcheck: false, autocomplete: "off" });
  const said = make("div"), save = button("Connect", null, "primary", { type: "submit" }), place = make("span", "do");
  const form = make("form", "", {}, make("div", "field", {}, make("label", "", { htmlFor: "address", textContent: "Address" }), field, p.address.about && small(p.address.about)), said, make("div", "foot", {}, save, place));
  const there = screen(pick, p.id === "other" ? "Connect something else" : `Connect ${p.name}`, form);
  let wait = null;
  const secure = () => { const url = URL.parse(field.value.trim()); return url?.protocol === "https:" && url.host.includes(".") ? url : null; };
  const offer = () => {                               // only what goes to an https address passes the secrets container, which puts the secret in
    const url = p.secret && secure();
    if (!url) { place.replaceChildren(); wait = null; return; }
    wait ??= waiter(p, there, place, start => button(replace ? "Replace key" : "Add a key, if it needs one", start, "quiet"), replace, () => { wait = null; });
    wait.goesTo(url.host);
  };
  field.oninput = () => { said.replaceChildren(); offer(); };
  form.onsubmit = async e => {
    e.preventDefault();
    if (!field.value.trim()) return field.focus();
    save.disabled = true; save.textContent = "Connecting…"; said.replaceChildren();
    const r = await ask("connect", p.id, field.value.trim()).catch(() => ({ problem: AWAY }));
    if (!there()) return;
    if (!r.problem) return models({ ...p, address: { ...p.address, now: field.value.trim() } });
    save.disabled = false; save.textContent = "Connect"; said.replaceChildren(wrong(r.problem));
  };
  offer();
  field.focus();
}

// ---- which model, and a test of it ----

// With connecting, the provider is given its secret first. It is asked again then too, if that fails
async function models(p, connecting) {
  const find = make("input", "", { ariaLabel: "Search models", placeholder: "Search models", spellcheck: false, autocomplete: "off", disabled: true });
  const list = make("div", "list", {}, spin("Asking for the models")), said = make("div"), text = make("span", "note grow", { role: "status" }), change = make("span", "do"), start = button("Start", null, "primary", { disabled: true });
  const there = screen(pick, `Pick a model from ${p.name}`,
    make("div", "models", {}, make("label", "find", {}, draw("search"), find), list), said, make("div", "foot", {}, text, change, start));
  const rest = () => {
    text.textContent = "Novum also repairs itself with this model. You can pick another in any chat.";
    change.replaceChildren(p.secret && (p.secret.saved || !p.address) ? button("Replace key", () => connect(p, true), "quiet") : p.address ? button("Change address", () => connect(p), "quiet") : "");
    start.textContent = "Start";
  };
  rest();
  let chosen = null;
  const lost = () => ({ models: [], problem: AWAY }), linked = connecting ? await ask("connect", p.id).catch(lost) : {};
  const got = linked.problem ? { models: [], problem: linked.problem } : await ask("models", p.id).catch(lost);
  if (!there()) return;
  if (got.problem || !got.models.length) {
    list.replaceChildren(wrong(got.problem ?? "It has no models yet."));
    start.disabled = false; start.textContent = "Try again"; start.onclick = () => models(p, connecting); text.textContent = "";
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
    const r = await ask("pick", p.id, mine).catch(() => ({ problem: AWAY }));
    if (!there()) return;
    if (!r.problem) return done(p.id, mine);
    list.inert = find.disabled = false;
    rest(); start.disabled = false; start.textContent = "Try again"; text.textContent = "";
    said.replaceChildren(wrong(r.problem, "The test message failed."));
  };
}
function done(provider, model) {
  novum.notify("Providers/picked", { provider, model });       // Chat looks at once then
  if (first) novum.looks();                           // the last step
  novum.close(first ? "Chat/chat" : undefined);
}

pick();
