// ---- the box that says what novum is repairing, or that the page is not connected to it ----

import { $, el, icon, post, state } from "./common.js";
import { refresh, useBuiltIn, versions } from "./sync.js";
import { go } from "./views.js";

// It is there only when a repair takes long, or needs the user. core/repair decides that, and gives the title and what happened. says is what the agent wrote.
const box = $("#repair");
const parts = {}, part = (name, tag, cls, props) => parts[name] = el(tag, cls, props);
let now = null, more = false, own = "";
let off = null, timers = [];      // what the box says while novum does not answer. To the user the page is novum, so it must not say that novum is off

const act = (path, body) => post("/apps/repair/api/" + path, { what: now.what, ...body }).then(r => { refresh(); return r.ok; }, () => false);
const top = part("top", "div", "top"), agent = el("div", "agent"), form = part("form", "form", "say");
top.append(part("title", "b"), el("button", "quiet", { type: "button", title: "Hide", ariaLabel: "Hide", innerHTML: icon("close"), onclick: () => { if (off) box.hidden = true; else act("hide"); } }));
form.append(part("text", "input", "", { ariaLabel: "Message about this repair", placeholder: "Say something about this", autocomplete: "off" }), el("button", "primary", { title: "Send", ariaLabel: "Send", innerHTML: icon("send") }));
form.onsubmit = async e => {
  e.preventDefault();
  const text = parts.text.value.trim();
  if (!text) return;
  parts.text.value = "";
  if (!await act("say", { text })) parts.text.value ||= text;      // it was not sent
};
agent.append(part("says", "p", "says"), part("asked", "p", "asked"), part("answers", "div", "answers"), part("builtIn", "button", "built-in", { type: "button", onclick: () => useBuiltIn(true) }), part("wrong", "p", "wrong"), form,
  part("more", "button", "more", { type: "button", onclick: () => { more = !more; draw(); } }));
box.append(top, part("since", "p", "since"), agent);

const ago = seconds => { const m = Math.round(seconds / 60), h = Math.round(m / 60); return m < 1 ? "just now" : m < 60 ? `${m} minute${m > 1 ? "s" : ""} ago` : h < 48 ? `${h} hour${h > 1 ? "s" : ""} ago` : `${Math.round(h / 24)} days ago`; };
const time = () => { if (now && !off) parts.since.textContent = `${now.happened} ${ago(Date.now() / 1000 - now.since)}.`; };
setInterval(time, 20000);

addEventListener("news", e => {
  const value = e.detail.repair, before = own;
  own = JSON.stringify(state.versions);
  if (own === before && JSON.stringify(value) === JSON.stringify(now)) return;
  if (value?.what !== now?.what) more = false;
  now = value;
  draw();
});
addEventListener("answers", e => {                    // Most of the time novum only starts again, which nobody has to know
  const yes = e.detail;
  if (yes === !timers.length) return;
  timers.forEach(clearTimeout);
  const say = (title, text) => { off = { title, text }; draw(); };
  timers = yes ? [] : [setTimeout(say, 10000, "Reconnecting…", "Your agent can't answer until this page is connected again."),
    setTimeout(say, 60000, "Not connected", "This page can't reach the computer that your agent runs on. Check that it is on, and that Novum is started there. The page connects again by itself.")];
  if (yes && off) { off = null; draw(); }
});
function draw() {
  box.hidden = !now && !off;
  agent.hidden = !!off;
  if (off) { parts.title.textContent = off.title; parts.since.textContent = off.text; }
  if (!now || off) return;
  time();
  parts.title.textContent = now.title;
  parts.says.textContent = now.says || "Finding out what is wrong.";
  parts.asked.textContent = now.asked; parts.asked.hidden = !now.asked;
  parts.answers.replaceChildren(...now.answers.map((text, i) => el("button", i ? "" : "primary", { type: "button", textContent: text, onclick: () => act("say", { text }) })),
    ...(now.model ? [el("button", "primary", { type: "button", textContent: "Choose a model", onclick: () => go("Providers/main") })] : []));
  // The agent's own version can be what is broken, and then the built-in one works. It can also be in the way of picking a model
  const { names, off: isOff } = state.versions;
  parts.builtIn.hidden = isOff || !versions() || !(now.model || now.what.replace("apps/", "") in names);
  parts.builtIn.textContent = `Use the built-in ${versions()}`;
  parts.wrong.textContent = now.wrong; parts.wrong.hidden = !more;
  form.hidden = !more || !now.talk;
  parts.more.hidden = !now.wrong && !now.talk;
  parts.more.textContent = more ? "Less" : "More"; parts.more.ariaExpanded = more;
}

// The user can drag it by its title. It stays there until the page loads again
top.onpointerdown = e => {
  if (e.button || e.target.closest("button")) return;
  const at = box.getBoundingClientRect(), x = e.clientX - at.right, y = e.clientY - at.bottom, keep = (v, most) => Math.max(8, Math.min(v, most - 8)) + "px";
  top.setPointerCapture(e.pointerId);
  top.onpointermove = e => {
    box.style.right = keep(innerWidth - (e.clientX - x), innerWidth - at.width);
    box.style.bottom = keep(innerHeight - (e.clientY - y), innerHeight - at.height);
  };
  top.onlostpointercapture = () => { top.onpointermove = null; };
};
