// The Secrets window. The secrets container serves it, and not the agent's, so what the user types here never passes through the computer that the agent is on.
// It is a window of its own and never in a frame, because what is beside it in a page can take the focus, and with it what the user types.
(() => {
const $ = s => document.querySelector(s), el = (tag, props, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; };
const said = (text, wrong) => { $("#said").textContent = text; $("#said").className = wrong ? "wrong" : ""; };
const NO_ANSWER = "The secrets container does not answer. Try again.", USUAL = "Authorization";

// Where the user sent each secret from this browser. The agent can add a secret too, with an address of its own, so what is saved there must not be filled in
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

let old = null;
function form(s) {
  const place = s && known.get(s.name);
  old = s;
  $("form").reset(); said("");
  $("#hosts").value = place ? place.hosts.join("\n") : "";
  $("#one h1").textContent = s ? `Replace ${s.name}` : "Add secret";
  $("#named").hidden = !!s; $("#what").textContent = s ? "New secret" : "Secret";
  $("#header").value = place?.header ?? USUAL;
  $("details").open = $("#header").value !== USUAL || !!s && !place && s.header !== USUAL;
  $("#hint").textContent = s && !place ? `Enter this again, to be sure that it is right. The old one goes to ${s.hosts.join(", ")}${s.header === USUAL ? "" : `, in the header ${s.header}`}.` : "One address on each line. The secret is never sent anywhere else.";
  lines(); show(true);
  $(s ? "#secret" : "#name").focus();
}
function show(one) { $("#one").hidden = !one; $("#all").hidden = one; if (!one) $("form").reset(); }

// A view can open this window for one secret with novum.secrets(), as Model providers does, with the name and the only address in the link: #light&name=openai&host=api.openai.com&header=Authorization.
// Anybody can make such a link, also the agent, so the address is what the user sees first, right above the button. A saved one is not used.
let wanted = null;
async function want(name, host, header) {
  const saved = await ask("GET", "/secrets"), is = n => saved.find(s => s.name === n);
  let free = name;
  for (let n = 2; is(free) && !is(free).hosts.includes(host); n++) free = `${name}-${n}`;      // the name is taken by a secret for something else
  form(is(free) ?? null);
  $("#name").value = free; $("#hosts").value = host; $("#header").value = header || USUAL;
  $("#one h1").textContent = `${old ? "Replace" : "Add"} ${free}`;
  $("#only b").textContent = host;
  for (const s of ["#named", "#where", "#hint", "#more", "#back"]) $(s).hidden = true;
  $("#only").hidden = false; $("#secret").focus();
  wanted = free;
}
const lines = () => { $("#hosts").rows = $("#hosts").value.split("\n").length; };      // the box is as high as what is in it
$("#hosts").oninput = lines;
// People paste a whole address, so only the host of it is taken
const typed = () => [...new Set($("#hosts").value.split(/[\s,]+/).map(h => h.replace(/^https:\/\//i, "").replace(/\/.*$/, "").toLowerCase()).filter(Boolean))];
// The browser would take the line breaks out and save something else, without a word
$("#secret").onpaste = $("#secret").ondrop = e => {
  if (!/[\r\n]/.test((e.clipboardData ?? e.dataTransfer).getData("text").trim())) return;
  e.preventDefault();
  said("The secret has a line break in it, and that cannot be sent.", true);
};
$("#add").onclick = $("#none button").onclick = () => form(null);
const back = () => { show(false); said(""); ($("#add").hidden ? $("#none button") : $("#add")).focus(); };
$("#back").onclick = back;
addEventListener("keydown", e => { if (e.key === "Escape" && !$("#one").hidden && !wanted) back(); });
$("form").onsubmit = async e => {
  e.preventDefault();
  const hosts = typed(), name = old?.name ?? $("#name").value.trim().toLowerCase().replace(/\s+/g, "-"), secret = $("#secret").value, header = $("#header").value.trim() || USUAL;
  const missing = !name ? ["#name", "Give it a name."] : !secret.trim() ? ["#secret", "Enter the secret."] : !hosts.length ? ["#hosts", "Enter an address, such as api.github.com."] : null;
  if (missing) { said(missing[1], true); $(missing[0]).focus(); return; }
  const save = $("form > .primary");
  save.disabled = true;
  try {
    const now = await (old ? ask("PUT", at(name), { hosts, header, secret }) : ask("POST", "/secrets", { name, hosts, header, secret }));
    known.set(name, { hosts: now.hosts, header: now.header });
    if (wanted) {
      $("form").reset(); $("#one").hidden = true; $("#done").hidden = false; $("#done h1").textContent = `${name} is saved.`; said("");
      window.close();     // the browser allows it if a view opened this. If not, the text says what to do
      return;
    }
    await list(); show(false); $("#add").focus();
    said(old ? `${name} is replaced.` : `${name} is saved. Your agent can use it now.`);
  } catch (wrong) { said(wrong.message, true); }
  save.disabled = false;
};

window.opener = null;       // the view that opened it only looks if this window is still open
const link = new URLSearchParams(location.hash.slice(1));
for (const scheme of ["light", "dark"]) if (link.has(scheme)) document.documentElement.style.colorScheme = scheme;      // as novum's page is now
if (link.get("name") && link.get("host")) $("#all").hidden = true;      // so that the list is not seen for a moment
(link.get("name") && link.get("host") ? want(link.get("name"), link.get("host").toLowerCase(), link.get("header")) : list()).catch(e => said(e.message, true));
})();
