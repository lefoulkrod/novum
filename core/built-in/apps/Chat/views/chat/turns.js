import { markdown } from "./markdown.js";
import { copy, el, fileBox, fileName, first, icon, plain, press } from "./parts.js";

// What the model wrote for a tool so far. It is the text of an object that may stop anywhere.
export function soFar(text) {
  const part = name => { const found = text.match(new RegExp(`"${name}"\\s*:\\s*("(?:[^"\\\\]|\\\\(?:u[0-9a-fA-F]{4}|[^u]))*)`)); try { return found ? JSON.parse(found[1] + '"') : undefined; } catch { return undefined; } };
  return { command: part("command") ?? "", why: part("why"), path: part("path") };
}

// What the last line of a result says, if the user should know it
const how = line => /^\[(exit code (?!0\b)|the shell |not shown)/.test(line) ? "failed" : /^\[still running/.test(line) ? "in the background" : /^\[(not run|the user pressed stop)/.test(line) ? "not run" : "";

// The steps of a turn in parts. One ends where the user added something, or with an answer after which a command in the background woke the agent. Each is
// {added, steps, answer, took}. The answer of the last one is that of the turn.
export function partsOf(t) {
  const part = (from, more) => ({ steps: [], answer: [], from, to: from, ...more }), all = [part(t.times[0])];
  for (const s of t.steps) {
    if (s.kind === "added") all.push(part(s.time, { added: s }));
    else if (s.kind === "woken") { const p = all.at(-1); p.answer = endOf(p.steps); all.push(part(s.time)); }
    else { const p = all.at(-1); p.steps.push(s); p.to = s.time ?? p.to; }
  }
  if (!t.running) all.at(-1).to = t.times.at(-1);
  return all.map(p => ({ ...p, took: p.to - p.from || 0 }));
}
function endOf(steps) {        // takes what it said last off the steps
  let n = steps.length;
  while (n && steps[n - 1].kind === "said") n--;
  return steps.splice(n);
}
export function lasted(ms, short) {
  const s = Math.max(1, Math.round(ms / 1000)), [n, unit, brief] = s < 60 ? [s, "second", "s"] : s < 3600 ? [Math.round(s / 60), "minute", "min"] : [Math.round(s / 3600), "hour", "h"];
  return short ? `${n} ${brief}` : `${n} ${unit}${n === 1 ? "" : "s"}`;
}

// A turn is one thing the user asked, and all that the agent did and said about it, up to its answer. What the user adds while it works is one of its steps, of the
// kind added. What an app, a program or another chat sent is like what the user asked, and has by, which says who that is. When a command in the background ends after the answer, the agent goes on in the same turn. What is only for the model is not shown.
export function turnsOf(chat, from) {
  const all = [], behind = new Map(); let t, calls = [];      // behind: the commands in the background, by their pid
  const { draft } = chat;        // what the agent is writing now is shown like a message
  const goOn = time => {          // after its answer, because something woke it. held has the notes that came after that answer, which are of the next turn if it does not go on
    if (t.over && !t.stopped && !t.notice) t.steps.push({ kind: "woken", key: time + "w", time: t.held[0]?.time ?? time });
    t.steps.push(...t.held.splice(0)); t.over = t.notice = false;
  };
  [...chat.messages, ...(draft ? [{ role: "assistant", for: "both", content: draft.text, thinking: draft.thinking, tool_calls: draft.calls.map(c => ({ name: c.name, arguments: soFar(c.arguments) })) }] : [])].forEach((m, i) => {
    if (i < from) return;
    const came = cameWith(m), { pictures } = came;
    if (m.for === "model") {
      if (!t || m.event !== "ended" && m.event !== "stopped") return;
      if (m.time) t.times.push(m.time);
      if (m.event === "stopped") { t.stopped = t.over = true; return; }
      const { command: pid, status } = m.attached?.[0] ?? {}, s = behind.get(String(pid));
      if (!t.stopped) goOn(m.time);
      if (s) { behind.delete(String(pid)); t.steps.push({ ...s, parts: [["Result", m.content]], pictures, how: { "exit code 0": "", "the user stopped it": "stopped", interrupted: "interrupted" }[status] ?? "failed", took: m.time - s.began || 0, key: i + "e", time: m.time }); }
      return;
    }
    const by = m.role === "system" && m.from.app !== "Chat" ? m.from : null, asked = m.role === "user" || by;
    if (!t || t.over && asked) all.push(t = { asks: [], pictures: [], files: [], sides: [], quotes: [], steps: t?.held.splice(0) ?? [], held: [], times: [], start: i, over: false });
    if (m.time) t.times.push(m.time);
    if (m.event === "room") { t.room = m.content; return; }
    if (m.for === "user" && !asked) t.hidden = true;        // the agent made room
    if (asked) {
      const text = String(m.content ?? ""), said = { text, by, ...came };
      t.notice = !!by && m.for === "user" && (!t.asks.length || t.over);       // it is only for the user. An answer that follows is from before the agent made room
      t.asks.push(text); t.name ??= asks(m); t.over = t.notice;
      if (t.head === undefined && t.steps.every(s => s.kind === "note")) Object.assign(t, said, { head: text });
      else t.steps.push({ kind: "added", title: asks(m), parts: [], ...said, key: i + "u", time: m.time });
      return;
    }
    if (m.role === "tool") {
      let s = calls.shift();
      if (!s) t.steps.push(s = { kind: "output", title: "", parts: [], pictures: [], key: i });
      s.parts.push(["Result", m.content]); s.pictures.push(...pictures); s.done = true; s.time = m.time;
      const end = String(m.content ?? "").trim().split("\n").at(-1), pid = end.match(/^\[still running, pid (\d+)/)?.[1];
      s.how = how(end); s.took = m.time - s.began || 0;
      if (pid) behind.set(pid, s);
      return;
    }
    if (m.role === "system") {
      (t.over ? t.held : t.steps).push({ kind: "note", title: first(m.content), parts: [["", m.content]], pictures, key: i + "s", time: m.time });
      return;
    }
    goOn(m.time);
    const text = String(m.content ?? "");
    if (m.thinking) t.steps.push({ kind: "thinking", title: first(m.thinking), parts: [["", m.thinking]], pictures: [], key: i + "t", time: m.time, running: i === chat.messages.length && !text && !draft.calls.length });
    if (text.trim()) t.steps.push({ kind: "said", title: plain(text), text, parts: [], pictures: [], shows: Object.fromEntries((m.attached ?? []).map(a => [a.of, chats.picture(a.picture)])), coming: i === chat.messages.length, key: i + "a", time: m.time });
    calls = [m.tool_calls ?? []].flat().map((c, n) => {       // a model can send a command that is not text, or no command at all
      const at = { kind: "command", pictures: [], key: i + "c" + n, began: m.time }, path = String(c?.arguments?.path ?? "");
      if (c?.name === "look") return { ...at, title: path ? `Look at ${fileName(path)}` : "Look at a picture", why: true, parts: [["Picture", path]] };
      const cmd = String(c?.arguments?.command ?? JSON.stringify(c));
      const why = c?.arguments?.why, said = typeof why === "string" && why.trim();     // what the agent says it is for
      return { ...at, title: said || cmd.split("\n")[0], why: !!said, parts: [["Command", cmd]], written: i === chat.messages.length ? cmd : null };
    });
    t.steps.push(...calls);
    t.over = !calls.length;
  });
  if (chat.running && t?.held.length) goOn();
  if (chat.running && t) { t.running = true; for (const s of calls) s.running = !s.done; }
  for (const pid of chat.background) { const s = behind.get(String(pid)); if (s) s.running = true; }
  if (t) t.waits = !t.running && chat.background.length > 0;      // it has answered, and goes on when a command in the background ends
  if (draft?.again && t) t.steps.push({ kind: "again", title: first(draft.again), parts: [["", draft.again]], pictures: [], key: "again", running: true });
  for (const x of all) {        // the answer is what it said last. What it said on the way is one of the steps.
    x.answer = endOf(x.steps); x.steps.push(...x.held.splice(0));
    const last = x.steps.findLastIndex(s => s.kind === "said");
    x.failed = !x.over && !x.running && !x.stopped;
    if (!x.answer.length && !x.running && last > x.steps.findLastIndex(s => s.kind === "added" || s.kind === "woken")) x.answer = x.steps.splice(last, 1);
    x.before = partsOf(x).flatMap(p => p.answer);       // the answers before it in the same turn
    x.writing = !!draft && x.running && x.answer.length > 0;
  }
  return all;
}

export const titleOf = t => first(t.name ?? t.steps[0]?.title);
const words = all => all.map(s => s.text).join("\n\n").replace(/^ {0,3}(```+|~~~+) *answers[\s\S]*?(^ {0,3}\1.*$|$(?![\s\S]))/gim, "").trimEnd();       // without the buttons under it
export const said = t => words([...t.before, ...t.answer]);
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
export const copyAnswer = t => copy("Copy the answer", () => words(t.answer), true);
export function asked(t, openSide, toQuote) {         // what a turn is about, for the top
  const text = el("div", "text", t.head === undefined ? first(t.steps[0]?.title) : t.head.trim() || titleOf(t));
  text.classList.toggle("long", text.textContent.length > 130);
  text.onclick = () => getSelection().isCollapsed && text.classList.toggle("all");
  return [...(t.head !== undefined ? [] : [el("div", "label", "novum told the agent")]), ...writer(t.by), ...quoted(t.quotes, toQuote), text, ...t.sides.map(side => told(side, openSide))];
}
export function added(s, openSide, toQuote) {      // what the user added while the agent worked
  const box = el("div", "added"), files = el("div", "files");
  files.append(...sent(s)); box.append(...writer(s.by), ...quoted(s.quotes, toQuote), el("div", "text", s.text.trim() || s.title), ...s.sides.map(side => told(side, openSide)), files);
  box.dataset.key = s.key;
  return box;
}
const SENDERS = { app: ["app", "app"], program: ["command", "program"], chat: ["said", "another chat"] };
export function sender(by) {        // who sent it, if that was not the user: a drawing, the name, and what that is
  const [[kind, name]] = Object.entries(by), [drawing, what] = SENDERS[kind];
  return [drawing, name, what];
}
function writer(by) {
  if (!by) return [];
  const [drawing, name, what] = sender(by), row = el("div", "by");
  row.innerHTML = icon(drawing); row.append(el("b", "", name), el("span", "", what));
  return [row];
}
function quoted(quotes, go) {      // the words that it is about, over it. go: shows where they are from
  return quotes.map(q => Object.assign(press("quote", "", q.quote, () => go(q)), { disabled: !go, title: q.quote }));
}
function told(side, openSide) {       // the side question that the agent was told of
  const b = press("quiet told", icon("ask"), side.questions === 1 ? "1 question from the side" : `${side.questions} questions from the side`, () => openSide(side.chat));
  b.title = "Open the side question";
  return b;
}
export const sent = t => [...t.pictures.map(p => { const img = picture(p); img.onclick = () => img.classList.toggle("all"); return img; }), ...t.files.map(f => fileBox(fileName(f)))];
export const answerOf = t => [...t.before, ...t.answer].flatMap(s => [textOf(s), ...s.pictures.map(picture)]);

export function cameWith(m) {        // what came with a message, each kind by itself
  const all = m.role === "assistant" ? [] : m.attached ?? [];        // those of the agent are in its words
  return { pictures: all.filter(a => a.picture).map(a => ({ path: a.picture, src: chats.picture(a.small ?? a.picture) })), files: all.filter(a => a.file).map(a => a.file), quotes: all.filter(a => a.quote), sides: all.filter(a => a.chat) };
}
export function asks(m) {        // what somebody asked, in one line. It can have only files, or only what came out of a side question
  const came = m.attached ?? [];
  return first(m.content) || came.map(a => a.picture ?? a.file).filter(Boolean).map(fileName).join(", ") || came.filter(a => a.chat).map(s => fromSide(s.asked)).join(", ");
}
export const fromSide = asked => `From the side: ${first(asked)}`;
export const sideText = s => s.talk.flatMap(t => [t.asked, t.answer]).join(" ").replace(/[*`]/g, "").replace(/\s+/g, " ");
