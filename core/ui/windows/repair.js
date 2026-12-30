// ---- the box that says what novum is repairing ----

import { $, el, icon, post } from "./common.js";
import { openSetup } from "./setup.js";
import { refresh } from "./sync.js";

// It is there only when a repair takes long, or needs the user. core/repair decides that, and gives the title and what happened. says is what the agent wrote.
const box = $("#repair");
const parts = {}, part = (name, tag, cls, props) => parts[name] = el(tag, cls, props);
let now = null, more = false;

const act = (path, body) => post("/apps/repair/api/" + path, { what: now.what, ...body }).then(() => refresh(), () => {});
const top = part("top", "div", "top"), agent = el("div", "agent"), form = part("form", "form", "say");
top.append(part("title", "b"), el("button", "quiet", { type: "button", title: "Hide", ariaLabel: "Hide", innerHTML: icon("close"), onclick: () => act("hide") }));
form.append(part("text", "input", "", { ariaLabel: "Message about this repair", placeholder: "Say something about this", autocomplete: "off" }), el("button", "primary", { title: "Send", ariaLabel: "Send", innerHTML: icon("send") }));
form.onsubmit = e => {
  e.preventDefault();
  const text = parts.text.value.trim();
  if (text) { parts.text.value = ""; act("say", { text }); }
};
agent.append(part("says", "p", "says"), part("asked", "p", "asked"), part("answers", "div", "answers"), part("wrong", "p", "wrong"), form,
  part("more", "button", "more", { type: "button", onclick: () => { more = !more; draw(); } }));
box.append(top, part("since", "p", "since"), agent);

const ago = seconds => { const m = Math.round(seconds / 60), h = Math.round(m / 60); return m < 1 ? "just now" : m < 60 ? `${m} minute${m > 1 ? "s" : ""} ago` : h < 48 ? `${h} hour${h > 1 ? "s" : ""} ago` : `${Math.round(h / 24)} days ago`; };
const time = () => { if (now) parts.since.textContent = `${now.happened} ${ago(Date.now() / 1000 - now.since)}.`; };
setInterval(time, 20000);

export function repair(value) {                       // from sync.js, each time that the page is told what is new
  if (JSON.stringify(value) === JSON.stringify(now)) return;
  if (value?.what !== now?.what) more = false;
  now = value;
  draw();
}
function draw() {
  box.hidden = !now;
  if (!now) return;
  time();
  parts.title.textContent = now.title;
  parts.says.textContent = now.says || "Finding out what is wrong.";
  parts.asked.textContent = now.asked; parts.asked.hidden = !now.asked;
  parts.answers.replaceChildren(...now.answers.map((text, i) => el("button", i ? "" : "primary", { type: "button", textContent: text, onclick: () => act("say", { text }) })),
    ...(now.model ? [el("button", "primary", { type: "button", textContent: "Choose a model", onclick: openSetup })] : []));
  parts.wrong.textContent = now.wrong; parts.wrong.hidden = !more;
  form.hidden = !more || !now.talk;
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
