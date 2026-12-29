// The Secrets window. The proxy serves it, not novum, so what the user types here never passes through the computer that the agent is on.
// It is a window of its own and never in a frame, because what is beside it in a page can take the focus, and with it what the user types.
(() => {
const $ = s => document.querySelector(s), el = (tag, props) => Object.assign(document.createElement(tag), props);
const said = (text, wrong) => { $("#said").textContent = text; $("#said").className = wrong ? "wrong" : ""; };
const NO_ANSWER = "The proxy, which has your secrets, does not answer. Try again.";

async function ask(method, path, body) {
  const r = await fetch(path, { method, headers: { "Content-Type": "application/json" }, body: body && JSON.stringify(body) }).catch(() => { throw Error(NO_ANSWER); });
  const answer = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(answer.error ? answer.error[0].toUpperCase() + answer.error.slice(1) + "." : NO_ANSWER);
  return answer;
}

async function list() {
  const saved = await ask("GET", "/secrets");
  $("#saved").replaceChildren(...saved.map(k => {
    const row = el("li"), what = el("div", { className: "what" }), title = k.name;
    what.append(el("b", { textContent: title }), el("span", { textContent: k.hosts.join(", ") + (k.header === "Authorization" ? "" : `, in the header ${k.header}`) }));
    const button = el("button", { textContent: "Remove", ariaLabel: `Remove ${title}` });
    button.onclick = () => {
      if (!button.className) { button.className = "danger"; button.textContent = "Yes, remove it"; button.ariaLabel = `Yes, remove ${title}`; return; }      // the second click does it
      button.disabled = true;
      act(() => ask("DELETE", `/secrets/${encodeURIComponent(k.name)}`), `${title} is removed. It still works at the service until you end it there.`);
    };
    button.onblur = () => { button.className = ""; button.textContent = "Remove"; button.ariaLabel = `Remove ${title}`; };
    row.append(what, button);
    return row;
  }));
  if (!saved.length) $("#saved").append(el("li", { className: "none", textContent: "There are no secrets yet." }));
}
async function act(change, done) {
  let wrong = "";
  try { await change(); } catch (e) { wrong = e.message; }
  try { await list(); } catch (e) { wrong ||= e.message; }
  said(wrong || done, wrong);
  return !wrong;
}

// A saved secret cannot be changed. To use another one or other addresses, the user removes it and adds it again.
$("#new").onsubmit = async e => {
  e.preventDefault();
  const save = $("#new button"), name = $("#name").value.trim().toLowerCase().replace(/\s+/g, "-");
  save.disabled = true;
  if (await act(() => ask("POST", "/secrets", { name, hosts: hosts($("#hosts").value), header: $("#header").value.trim(), secret: $("#secret").value.trim() }), `${name} is saved. Your agent can use it now.`)) $("#new").reset();
  save.disabled = false;
};
// People paste a whole address, so only the host of it is taken
const hosts = text => text.split(/[\s,]+/).filter(Boolean).map(h => h.replace(/^https:\/\//i, "").replace(/\/.*$/, ""));

if (/^#(light|dark)$/.test(location.hash)) document.documentElement.style.colorScheme = location.hash.slice(1);      // as novum's page is now
list().catch(e => said(e.message, true));
})();
