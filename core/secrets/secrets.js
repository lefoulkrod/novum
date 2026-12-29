// The Secrets window. The proxy serves it, not novum, so what the user types here never passes through the computer that the agent is on.
// It is a window of its own and never in a frame, because what is beside it in a page can take the focus, and with it what the user types.
(() => {
const $ = s => document.querySelector(s), el = (tag, props, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
const said = (text, wrong) => { $("#said").textContent = text; $("#said").className = wrong ? "wrong" : ""; };
const NO_ANSWER = "The proxy, which has your secrets, does not answer. Try again.", USUAL = "Authorization";

// Where the user sent each secret from this browser. The agent can add a secret too, with an address of its own, so what the proxy has must not be filled in
// for the user when a new one is typed. The agent cannot change this.
const known = {
  all: () => { try { return JSON.parse(localStorage.places) ?? {}; } catch { return {}; } },
  get: name => Object.hasOwn(known.all(), name) ? known.all()[name] : null,
  set: (name, place) => { try { localStorage.places = JSON.stringify({ ...known.all(), [name]: place }); } catch { /* then the user types it again */ } },
};

async function ask(method, path, body) {
  const r = await fetch(path, { method, headers: { "Content-Type": "application/json" }, body: body && JSON.stringify(body) }).catch(() => { throw Error(NO_ANSWER); });
  const answer = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(answer.error ? answer.error[0].toUpperCase() + answer.error.slice(1) + "." : NO_ANSWER);
  return answer;
}
const at = name => `/secrets/${encodeURIComponent(name)}`;
const place = s => s.hosts.join(", ") + (s.header === USUAL ? "" : ` · ${s.header}`);

// ---- the list ----

function row(s) {
  const li = el("li"), what = el("div", { className: "what" }), act = el("div", { className: "do" });
  const button = (text, onclick, cls = "quiet") => el("button", { textContent: text, className: cls, ariaLabel: `${text} ${s.name}`, onclick });
  const rest = () => {
    li.className = "";
    what.replaceChildren(el("b", { textContent: s.name }), el("span", { textContent: place(s) }));
    act.replaceChildren(...s.sign_in ? [] : [button("Replace", () => form(s))], button("Remove", sure));       // a sign-in renews itself
  };
  const sure = () => {
    li.className = "sure"; said("");
    what.replaceChildren(el("b", { textContent: `Remove ${s.name}?` }), el("span", { textContent: "After that, your agent can't use it." }));
    act.replaceChildren(button("Cancel", () => { rest(); act.lastChild.focus(); }), button("Remove", async () => {
      try { await ask("DELETE", at(s.name)); await list(); said(`${s.name} is removed. To end it for good, do that at the service too.`); } catch (e) { said(e.message, true); }
    }, "yes"));
    act.firstChild.focus();
  };
  rest();
  li.append(what, act);
  return li;
}
async function list() {
  const saved = await ask("GET", "/secrets");
  $("#saved").replaceChildren(...saved.map(row));
  $("#none").hidden = saved.length > 0; $("#add").hidden = !saved.length;
}

// ---- the form: a new secret, or another one in the place of old ----

let old = null, hosts = [];
function form(s) {
  const place = s && known.get(s.name);
  old = s; hosts = place ? [...place.hosts] : [];
  $("form").reset(); said("");
  $("#one h1").textContent = s ? `Replace ${s.name}` : "Add secret";
  $("#named").hidden = !!s; $("#what").textContent = s ? "New secret" : "Secret";
  $("#header").value = place?.header ?? USUAL;
  $("details").open = $("#header").value !== USUAL || !!s && !place && s.header !== USUAL;
  $("#hint").textContent = s && !place ? `Enter this again, to be sure that it is right. The old one goes to ${s.hosts.join(", ")}${s.header === USUAL ? "" : `, in the header ${s.header}`}.` : "It is never sent anywhere else.";
  chips(); show(true);
  $(s ? "#secret" : "#name").focus();
}
function show(one) { $("#one").hidden = !one; $("#all").hidden = one; if (!one) $("form").reset(); }
function chips() {
  $("#hosts").replaceChildren(...hosts.map(h => el("li", { textContent: h }, el("button", { type: "button", textContent: "×", ariaLabel: `Take away ${h}`, onclick: () => { hosts = hosts.filter(o => o !== h); chips(); $("#host").focus(); } }))));
}
function take() {                                     // the address that is typed. People paste a whole one, so only the host of it is taken
  for (const h of $("#host").value.split(/[\s,]+/).map(h => h.replace(/^https:\/\//i, "").replace(/\/.*$/, "").toLowerCase())) if (h && !hosts.includes(h)) hosts.push(h);
  $("#host").value = ""; chips();
}
$("#more").onclick = () => { take(); $("#host").focus(); };
$("#host").onkeydown = e => { if (e.key === "Enter" && e.target.value.trim()) { e.preventDefault(); take(); } };
$("#add").onclick = $("#none button").onclick = () => form(null);
const back = () => { show(false); said(""); ($("#add").hidden ? $("#none button") : $("#add")).focus(); };
$("#back").onclick = back;
addEventListener("keydown", e => { if (e.key === "Escape" && !$("#one").hidden) back(); });
$("form").onsubmit = async e => {
  e.preventDefault();
  take();
  const name = old?.name ?? $("#name").value.trim().toLowerCase().replace(/\s+/g, "-"), secret = $("#secret").value.trim(), header = $("#header").value.trim() || USUAL;
  const missing = !name ? ["#name", "Give it a name."] : !secret ? ["#secret", "Enter the secret."] : !hosts.length ? ["#host", "Add an address, such as api.github.com."] : null;
  if (missing) { said(missing[1], true); $(missing[0]).focus(); return; }
  const save = $("form > .primary");
  save.disabled = true;
  try {
    const now = await (old ? ask("PUT", at(name), { hosts, header, secret }) : ask("POST", "/secrets", { name, hosts, header, secret }));
    known.set(name, { hosts: now.hosts, header: now.header });
    await list(); show(false); $("#add").focus();
    said(old ? `${name} is replaced.` : `${name} is saved. Your agent can use it now.`);
  } catch (wrong) { said(wrong.message, true); }
  save.disabled = false;
};

if (/^#(light|dark)$/.test(location.hash)) document.documentElement.style.colorScheme = location.hash.slice(1);      // as novum's page is now
list().catch(e => said(e.message, true));
})();
