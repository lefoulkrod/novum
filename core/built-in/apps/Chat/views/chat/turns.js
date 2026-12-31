import { markdown } from "./markdown.js";
import { copy, el, fileBox, fileName, first, icon, plain, press } from "./parts.js";

const STOPPED = "[stopped by the user]";

// What the model wrote for a tool so far. It is the text of an object that may stop anywhere.
export function soFar(text) {
  const part = name => { const found = text.match(new RegExp(`"${name}"\\s*:\\s*("(?:[^"\\\\]|\\\\(?:u[0-9a-fA-F]{4}|[^u]))*)`)); try { return found ? JSON.parse(found[1] + '"') : undefined; } catch { return undefined; } };
  return { command: part("command") ?? "", why: part("why") };
}

// What the last line of a result says, if the user should know it
const how = line => /^\[(exit code (?!0\b)|the shell )/.test(line) ? "failed" : /^\[still running/.test(line) ? "in the background" : /^\[(not run|the user pressed stop)/.test(line) ? "not run" : "";

// The steps of a turn in parts: up to what the user added, and from there. Each is {added, steps, took}
export function partsOf(t) {
  const all = [{ steps: [], from: t.times[0], to: t.times[0] }];
  for (const s of t.steps) {
    if (s.kind === "added") all.push({ added: s, steps: [], from: s.time, to: s.time });
    else { const p = all.at(-1); p.steps.push(s); p.to = s.time ?? p.to; }
  }
  if (!t.running) all.at(-1).to = t.times.at(-1);
  return all.map(p => ({ ...p, took: p.to - p.from || 0 }));
}
export function lasted(ms, short) {
  const s = Math.max(1, Math.round(ms / 1000)), [n, unit, brief] = s < 60 ? [s, "second", "s"] : s < 3600 ? [Math.round(s / 60), "minute", "min"] : [Math.round(s / 3600), "hour", "h"];
  return short ? `${n} ${brief}` : `${n} ${unit}${n === 1 ? "" : "s"}`;
}

// A turn is one thing the user asked, and all that the agent did and said about it, up to its answer. What the user adds while it works is one of its steps, of the
// kind added. A message from novum that wakes the agent starts a turn too, without a head.
export function turnsOf(chat, from) {
  const all = []; let t, calls = [];
  const { draft } = chat;        // what the agent is writing now is shown like a message
  [...chat.messages, ...(draft ? [{ role: "assistant", content: draft.text, thinking: draft.thinking, tool_calls: draft.calls.map(c => ({ name: c.name, arguments: soFar(c.arguments) })) }] : [])].forEach((m, i) => {
    if (i < from) return;
    const pictures = [m.images || []].flat().map((path, n) => ({ path, src: chats.picture(i, n, chat.id) }));
    if (!t || t.over && m.role !== "assistant" && m.role !== "tool") all.push(t = { asks: [], pictures: [], files: [], told: [], steps: [], times: [], start: i, over: false });
    if (m.time) t.times.push(m.time);
    if (m.role === "user") {
      const text = String(m.content ?? ""), said = { text, pictures, files: chats.files(m), told: m.from_side ? [m.from_side] : [] };
      t.asks.push(text); t.name ??= asks(m); t.over = false;
      if (t.head === undefined && t.steps.every(s => s.kind === "note")) Object.assign(t, said, { head: text });
      else t.steps.push({ kind: "added", title: asks(m), parts: [], ...said, key: i + "u", time: m.time });
      return;
    }
    if (m.role === "tool") {
      let s = calls.shift();
      if (!s) t.steps.push(s = { kind: "output", title: "", parts: [], pictures: [], key: i });
      s.parts.push(["Result", m.content]); s.pictures.push(...pictures); s.done = true; s.time = m.time;
      s.how = how(String(m.content ?? "").trim().split("\n").at(-1)); s.took = m.time - s.began || 0;
      return;
    }
    if (m.role === "system") { t.steps.push({ kind: "note", title: first(m.content), parts: [["", m.content]], pictures, key: i + "s", time: m.time }); return; }
    const whole = String(m.content ?? ""), cut = whole.endsWith(STOPPED), text = cut ? whole.slice(0, -STOPPED.length).trimEnd() : whole;       // the user can stop it in the middle of an answer
    if (m.thinking) t.steps.push({ kind: "thinking", title: first(m.thinking), parts: [["", m.thinking]], pictures: [], key: i + "t", time: m.time, running: i === chat.messages.length && !text && !draft.calls.length });
    if (cut) t.stopped = true;
    if (text.trim()) t.steps.push({ kind: "said", title: plain(text), text, parts: [], pictures, shows: Object.fromEntries(Object.keys(m.shows ?? {}).map((path, n) => [path, chats.shown(i, n, chat.id)])), coming: i === chat.messages.length, key: i + "a", time: m.time });
    calls = [m.tool_calls ?? []].flat().map((c, n) => {       // a model can send a command that is not text, or no command at all
      const cmd = String(c?.arguments?.command ?? JSON.stringify(c));
      const why = c?.arguments?.why, said = typeof why === "string" && why.trim();     // what the agent says it is for
      return { kind: "command", title: said || cmd.split("\n")[0], why: !!said, parts: [["Command", cmd]], pictures: [], key: i + "c" + n, began: m.time, written: i === chat.messages.length ? cmd : null };
    });
    t.steps.push(...calls);
    t.over = !calls.length;
  });
  if (chat.running && t) { t.running = true; for (const s of calls) s.running = !s.done; }
  if (draft?.again && t) t.steps.push({ kind: "again", title: first(draft.again), parts: [["", draft.again]], pictures: [], key: "again", running: true });
  for (const x of all) {        // the answer is what it said last. What it said on the way is one of the steps.
    let n = x.steps.length;
    while (n && x.steps[n - 1].kind === "said") n--;
    x.answer = x.steps.splice(n);
    const last = x.steps.findLastIndex(s => s.kind === "said");
    x.failed = !x.over && !x.running && !x.stopped;
    if (!x.answer.length && !x.running && last > x.steps.findLastIndex(s => s.kind === "added")) x.answer = x.steps.splice(last, 1);
    x.writing = !!draft && x.running && x.answer.length > 0;
  }
  return all;
}

export const titleOf = t => first(t.name ?? t.steps[0]?.title);
export const said = t => t.answer.map(s => s.text).join("\n\n").replace(/^ {0,3}(```+|~~~+) *answers[\s\S]*?(^ {0,3}\1.*$|$(?![\s\S]))/gim, "").trimEnd();       // without the buttons under it
export function textOf(s) {         // what the agent said, with the pictures that are in it
  const text = markdown(s.text);
  for (const box of text.querySelectorAll(".shown")) {
    const src = s.shows[box.dataset.path], about = box.textContent, name = fileName(box.dataset.path), end = box.firstChild;
    if (!src) { if (!s.coming) end.append(` (there is no picture ${name})`); continue; }
    const way = (label, more) => Object.assign(el("a", "", label), { href: src, ...more });
    box.prepend(Object.assign(el("img"), { src, alt: about }));
    end.replaceChildren(el("span", "", about), way("Open", { target: "_blank", rel: "noopener" }), way("Save", { download: name }));
  }
  return text;
}
export const picture = p => Object.assign(el("img"), { src: p.src, alt: "Picture shown to the agent: " + p.path, title: p.path });
export const copyAnswer = t => copy("Copy the answer", () => said(t), true);
export function asked(t, openSide) {         // what a turn is about, for the top
  const text = el("div", "text", t.head === undefined ? first(t.steps[0]?.title) : t.head.trim() || titleOf(t));
  text.classList.toggle("long", text.textContent.length > 130);
  text.onclick = () => getSelection().isCollapsed && text.classList.toggle("all");
  return [...(t.head !== undefined ? [] : [el("div", "label", "novum told the agent")]), text, ...t.told.map(side => told(side, openSide))];
}
export function added(s, openSide) {      // what the user added while the agent worked
  const box = el("div", "added"), files = el("div", "files");
  files.append(...sent(s)); box.append(el("div", "text", s.text.trim() || s.title), ...s.told.map(side => told(side, openSide)), files);
  box.dataset.key = s.key;
  return box;
}
function told(side, openSide) {       // what the agent was told of a side question, in one line that opens
  const d = el("details", "told"), sum = el("summary");
  sum.innerHTML = icon("ask"); sum.append(side.questions === 1 ? "1 question from the side" : `${side.questions} questions from the side`);
  sum.insertAdjacentHTML("beforeend", icon("arrow", "icon arrow"));
  d.append(sum, el("pre", "", side.note), press("", "", "Open the side question", () => openSide(side.id)));
  return d;
}
export const sent = t => [...t.pictures.map(p => { const img = picture(p); img.onclick = () => img.classList.toggle("all"); return img; }), ...t.files.map(f => fileBox(fileName(f)))];
export const answerOf = t => t.answer.flatMap(s => [textOf(s), ...s.pictures.map(picture)]);

export const asks = m => first(m.content) || (m.files ?? []).map(fileName).join(", ") || (m.from_side ? fromSide(m.from_side.asked) : "");       // a message of the user in one line. It can have only files, or only what came out of a side question
export const fromSide = asked => `From the side: ${first(asked)}`;
export const sideText = s => s.talk.flatMap(t => [t.asked, t.answer]).join(" ").replace(/[*`]/g, "").replace(/\s+/g, " ");
