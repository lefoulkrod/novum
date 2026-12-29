// The Keys window. The proxy serves it, not novum, so what the user types here never passes through the computer that the agent is on.
// It is a window of its own and never in a frame, because what is beside it in a page can take the focus, and with it what the user types.
(() => {
const $ = s => document.querySelector(s), el = (tag, props) => Object.assign(document.createElement(tag), props);
const said = (text, wrong) => { $("#said").textContent = text; $("#said").className = wrong ? "wrong" : ""; };
const NO_ANSWER = "The proxy, which has your keys, does not answer. Try again.";
let services = [], picked = null;

async function ask(method, path, body) {
  const r = await fetch(path, { method, headers: { "Content-Type": "application/json" }, body: body && JSON.stringify(body) }).catch(() => { throw Error(NO_ANSWER); });
  const answer = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(answer.error ? answer.error[0].toUpperCase() + answer.error.slice(1) + "." : NO_ANSWER);
  return answer;
}

async function list() {
  const saved = await ask("GET", "/keys");
  $("#saved").replaceChildren(...saved.map(k => {
    const row = el("li"), what = el("div", { className: "what" }), title = services.find(s => s.name === k.name)?.title ?? k.name;
    // The addresses are always what the proxy has, not what is usual for the service
    what.append(el("b", { textContent: title }), el("span", { textContent: k.hosts.join(", ") }));
    const button = el("button", { textContent: "Remove", ariaLabel: `Remove ${title}` });
    button.onclick = () => {
      if (!button.className) { button.className = "danger"; button.textContent = "Yes, remove it"; button.ariaLabel = `Yes, remove ${title}`; return; }      // the second click does it
      button.disabled = true;
      act(() => ask("DELETE", `/keys/${encodeURIComponent(k.name)}`), `${title} is removed. The key itself still works until you end it at the service.`);
    };
    button.onblur = () => { button.className = ""; button.textContent = "Remove"; button.ariaLabel = `Remove ${title}`; };
    row.append(what, button);
    return row;
  }));
  if (!saved.length) $("#saved").append(el("li", { className: "none", textContent: "There are no keys yet." }));
  // A saved key cannot be changed, so a service that has one is not offered. To use another key, the user removes it first.
  const left = services.filter(s => !saved.some(k => k.name === s.name));
  $("#services").replaceChildren(...[...left, { title: "Other…" }].map(s => el("button", { type: "button", textContent: s.title, ariaPressed: "false", onclick: e => pick(s, e.target) })));
}
async function act(change, done) {
  let wrong = "";
  try { await change(); } catch (e) { wrong = e.message; }
  try { await list(); } catch (e) { wrong ||= e.message; }
  said(wrong || done, wrong);
  return !wrong;
}

function pick(service, button) {
  picked = service;
  $("#new").reset(); said("");
  $("#new").hidden = !service;
  for (const b of $("#services").children) b.ariaPressed = String(b === button);
  if (!service) return;
  for (const part of document.querySelectorAll(".other")) part.hidden = !!service.name;
  $("#name").required = $("#hosts").required = !service.name;
  $("#about").replaceChildren(...service.name
    ? [`It is sent only to ${service.hosts.join(", ")}. `, el("a", { href: service.get, target: "_blank", rel: "noreferrer", textContent: "Get a key" })]
    : ["It is sent only to the addresses you give here. Put a space between two."]);
  $(service.name ? "#key" : "#name").focus();
}
$("#cancel").onclick = () => pick(null);
$("#new").onsubmit = async e => {
  e.preventDefault();
  const { title, ...service } = picked.name ? picked : { title: $("#name").value.trim(), name: $("#name").value.trim().toLowerCase().replace(/\s+/g, "-"), hosts: hosts($("#hosts").value), header: $("#header").value.trim() };
  const save = $("#new .primary");
  save.disabled = true;
  const ok = await act(() => ask("POST", "/keys", { name: service.name, hosts: service.hosts, header: service.header, key: $("#key").value.trim() }), `${title} is saved. Your agent can use it now.`);
  save.disabled = false;
  if (ok) { const text = $("#said").textContent; pick(null); said(text); }
};
// People paste a whole address, so only the host of it is taken
const hosts = text => text.split(/[\s,]+/).filter(Boolean).map(h => h.replace(/^https:\/\//i, "").replace(/\/.*$/, ""));

if (/^#(light|dark)$/.test(location.hash)) document.documentElement.style.colorScheme = location.hash.slice(1);      // as novum's page is now
(async () => {
  try { services = await ask("GET", "/services.json"); await list(); } catch (e) { said(e.message, true); }
})();
})();
