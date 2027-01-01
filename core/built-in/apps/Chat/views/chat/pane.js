import { inline } from "./markdown.js";
import { $, el, fileBox, first, growAll, icon, press } from "./parts.js";
import { added, asked, asks, cameWith, copyAnswer, fromSide, lasted, partsOf, picture, sent, textOf, titleOf, turnsOf } from "./turns.js";
import { way } from "./way.js";

const KINDS = { command: "Ran", thinking: "Thought", note: "Note", output: "Result", said: "Said", again: "Trying again" };
const TEXT = ".added .text, :is(.earlier, .answer, .saying) :is(p, li, tr, pre, h1, h2, h3, h4, h5, h6)";       // the pieces to look for words in
const LINES = 6;        // of a command that is still being written
export const NONE = { id: "", messages: [], waiting: [], running: false, background: [], error: null, draft: null, about: {}, sides: [], problems: [], stats: {} };
const about = error => (error ?? "").split("\n").slice(1).join("\n");        // an error says why in its first line, and here exactly what went wrong

// One chat on the screen. The main chat is one, and the side question is another. more = { empty, bar, after, send, beside, asides, missed, drawn, openSide }
export function pane(root, more) {
  root.append($("#pane").content.cloneNode(true));
  const scroll = $(".scroll", root), box = $("textarea", root), drawn = {}, opened = new Set();
  const parts = Object.fromEntries(["bar", "asked", "sent", "did", "answer", "news", "queue", "stop", "stats", "below"].map(name => [name, $("." + name, root)]));     // found once, before a step can have the same class
  const part = name => parts[name];
  const field = $(".field", root), quoting = $(".quoted", root), chosen = $(".field .files", root), MOST = 200e6;      // the page holds all of a file in memory on its way
  let files = [], sending = false, aside = null, quote = null;        // what is sent with the next message: files as {file, box}, quote as {quote, time, said}, and a side question as {id, asked, box}
  let wanted = null, chat = NONE, all = [], at = null, news = false, asking = null, on, top;       // at: the turn on the screen, or null for the latest one. asking: what was just sent, until the chat has it
  const places = new Map(), turns = way($(".stage", root), go, more.beside, more.asides);       // places: where the user was in each turn
  box.placeholder = more.placeholder; box.ariaLabel = more.label;

  const put = (name, what, make) => {       // only what changed is drawn again, so the user's selection and place stay
    const text = JSON.stringify(what);
    if (drawn[name] === text) return;
    drawn[name] = text;
    if (name === "did" || name === "answer") growAll(part(name), make()); else part(name).replaceChildren(...make());
  };
  const latest = () => all.length - 1;
  const flat = e => e.textContent.toLowerCase().replace(/\s+/g, " ");
  function go(n, words) {        // words: what the user looked for, to show where it is
    at = n === null || n >= latest() ? null : Math.max(0, n);
    turns.show(false); draw(); box.focus({ preventScroll: true });
    const hit = words && [...scroll.querySelectorAll(TEXT)].find(e => !e.closest(".saying") && flat(e).includes(words));
    if (!hit) { if (words && all[n]) more.missed?.(n, words); return; }
    show(hit);
  }
  function reach() {             // goes to the message that was asked for, once the chat is here
    if (!wanted || !all.length) return;
    const { time, words } = wanted, n = all.findIndex(t => t.times.includes(time));
    wanted = null;
    if (n < 0) return;
    go(n);
    const asked = $(".asked .text", root), found = [...scroll.querySelectorAll(TEXT)], head = all[n].times[0] === time;        // head: it is what the turn is about, which is often said again in the answer
    const hit = (head ? [asked, ...found] : [...found, asked]).find(e => e && words.every(w => flat(e).includes(w))) ?? found.find(e => flat(e).includes(words[0]));       // they can be in different pieces of the message
    if (!hit) return;
    for (let d = hit.closest("details"); d; d = d.parentElement.closest("details")) d.open = true;       // it was said on the way
    show(hit);
  }
  function show(hit) {
    scroll.scrollTop += hit.getBoundingClientRect().top - scroll.getBoundingClientRect().top - scroll.clientHeight / 3;
    for (const x of root.querySelectorAll(".hit")) x.classList.remove("hit");
    hit.classList.add("hit"); hit.onanimationend = () => hit.classList.remove("hit");
  }
  const fit = () => { if (more.keep) sessionStorage[more.keep] = box.value; if (!CSS.supports("field-sizing", "content")) { box.style.height = "auto"; box.style.height = box.scrollHeight + "px"; } };     // after each change of the text. Not every browser has field-sizing

  function fold(s, i) {
    if (s.kind === "said") { const text = textOf(s); text.className += " saying"; text.append(...s.pictures.map(picture)); return text; }
    const d = el("details", `step ${s.kind}${s.why ? " why" : ""}`), sum = el("summary"), note = s.how || (s.took >= 1000 ? lasted(s.took, true) : "");
    d.dataset.key = `${chat.id} ${i}:${s.key}`; d.open = opened.has(d.dataset.key);
    sum.innerHTML = s.running ? '<i class="spin"></i>' : icon({ command: s.how === "failed" || s.how === "not run" ? "x" : "check", again: "note" }[s.kind] ?? s.kind);
    if (s.kind !== "command") sum.append(el("span", "kind", s.running && s.kind === "thinking" ? "Thinking" : KINDS[s.kind]));
    sum.append(el("span", "title", s.title || (s.kind === "command" ? "Writing a command" : "")), el("small", "", note));
    sum.insertAdjacentHTML("beforeend", icon("arrow", "icon arrow"));
    d.append(sum);
    for (const [label, body] of s.parts) { const p = el("pre", "", body); if (label) p.dataset.label = label; d.append(p); }
    d.append(...s.pictures.map(picture));
    return d;
  }
  function line(t, i, p, n, last) {      // the line for a part of what it did, which opens to the steps
    const count = p.steps.filter(s => s.kind === "command").length, steps = count === 1 ? "1 step" : count + " steps", took = p.took ? lasted(p.took) : "";
    const [drawing, says] = last && t.running ? ["", "Working"] : last && t.stopped ? ["stop", took && !t.before.length ? `Stopped after ${took}` : "Stopped"] : last && t.failed ? ["x", "Did not finish"]
      : count ? ["check", took ? `Worked for ${took}` : "Worked"] : p.steps.some(s => s.kind === "thinking") ? ["check", took ? `Thought for ${took}` : "Thought"] : ["note", "Note"];
    const d = el("details"), sum = el("summary"), list = el("div", "steps");
    d.dataset.key = `${chat.id} ${i}:all${n}`; d.open = opened.has(d.dataset.key);
    sum.innerHTML = drawing ? icon(drawing) : '<i class="spin"></i>';
    sum.append(el("span", "kind", says), el("span", "title", count ? steps + (last && t.running ? " so far" : "") : ""));
    sum.insertAdjacentHTML("beforeend", icon("arrow", "icon arrow"));
    list.append(...p.steps.map(s => fold(s, i)));
    d.append(sum, list);
    return d;
  }
  function did(t, i) {
    const parts = partsOf(t), now = parts.at(-1), out = parts.flatMap((p, n) => [...(p.added ? [added(p.added, more.openSide, toQuote)] : []),
      ...(p.steps.length || p === now && (t.stopped || t.failed || t.running && !t.answer.length) ? [line(t, i, p, n, p === now)] : []),
      ...p.answer.map(s => { const text = textOf(s); text.className += " earlier"; text.dataset.key = `${chat.id} ${i} ${s.key}`; return text; })]), tail = el("div", "tail");
    for (const s of t.running && !t.answer.length ? now.steps.slice(-3) : []) {       // the last things it did, and what it does now. The answer takes their place
      const row = el("div", s.running ? "now" : "");
      row.innerHTML = s.running ? '<i class="spin"></i>' : icon(s.how === "failed" ? "x" : "check");
      row.append(el("span", "", s.kind === "again" ? `Trying again soon. ${s.title}` : s.title || (s.running && s.kind === "command" ? "Writing a command" : KINDS[s.kind])));
      tail.append(row);
      if (s.written?.includes("\n")) tail.append(el("pre", "", s.written.split("\n").slice(-LINES).join("\n")));      // a long one, such as a file, can be read while it is written
    }
    return [...(t.hidden ? [hidden(i)] : []), ...out, tail];
  }
  function hidden(i) {         // the agent made room, and sees its summary in place of what it did here
    const d = el("details", "room"), sum = el("summary");
    d.dataset.key = `${chat.id} ${i}:room`; d.open = opened.has(d.dataset.key);
    sum.innerHTML = icon("note"); sum.append(el("span", "kind", "The agent has only a summary of this")); sum.insertAdjacentHTML("beforeend", icon("arrow", "icon arrow"));
    d.append(sum, el("pre", "", all.findLast(t => t.room)?.room ?? ""));
    return d;
  }
  function answer(t, i) {      // until there is an answer, what it said last on the way, which the user may still be reading
    const old = !t.answer.length && t.running, out = (old ? [partsOf(t).at(-1).steps.findLast(s => s.kind === "said")].filter(Boolean) : t.answer).flatMap(s => {
      const text = textOf(s);
      text.className += old ? " last" : " fade"; text.dataset.key = `${chat.id} ${i} ${s.key}`;
      return [text, ...(old ? [] : s.pictures.map(picture))];
    });
    const next = all.slice(i + 1).find(x => x.asks.length)?.asks[0].trim(), can = !t.running && !next;       // the buttons to answer with, until the user has answered
    for (const text of old ? [] : out) for (const set of text.querySelectorAll(".answers")) {
      set.dataset.key = `${can} ${next}`;
      for (const b of set.children) { b.disabled = !can; b.classList.toggle("picked", b.textContent === next); b.onclick = () => { send(b.textContent, [], null); box.focus(); }; }
    }
    if (t.answer.length && !t.writing && !t.failed) {
      const after = el("div", "after");
      after.append(copyAnswer(t), ...more.after());
      out.push(after);
    }
    if (t.waits) { const row = el("div", "waits"); row.innerHTML = '<i class="spin"></i>'; row.append("Working"); out.push(row); }
    return out;
  }
  function latestNews(wrong) {
    const t = all.at(-1), row = (cls, drawing, text) => { const d = el("div", cls); d.innerHTML = drawing; d.append(el("span", "", text), press("quiet", "", "Show", () => go(null))); return [d]; };
    return t.running ? row("", '<i class="spin"></i>', `Working on “${titleOf(t)}”`) : wrong ? row("wrong", icon("note"), `“${titleOf(t)}” did not work`)
      : news && t.answer.length && !t.stopped ? row("ready", icon("check"), `The answer to “${titleOf(t)}” is ready`) : [];
  }
  function queued(m) {         // what the agent has not read yet can be changed, or taken back
    const { pictures, files, quotes, sides } = cameWith(m), row = el("div"), text = el("span", "", asks(m)), tool = (drawing, label, then) => {
      const b = press("quiet", icon(drawing), "", async () => { b.disabled = true; try { await chats.back(m.time, chat.id); } catch { return; } then(); box.focus(); });      // if it is too late, it shows in the turn
      b.title = b.ariaLabel = label;
      return b;
    };
    text.title = m.content;
    row.append(text, ...([...pictures, ...files, ...sides].length ? [] : [tool("edit", "Change this message", () => { box.value = [m.content, box.value].filter(Boolean).join("\n\n"); fit(); if (quotes.length) cite(quotes[0]); })]), tool("x", "Take this message back", () => {}));
    return row;
  }
  function failed(error) {
    const box = el("div", "error"), other = press("retry", "", chat.connect ? "Connect" : "Model providers", () => novum.show("Providers/main")), retry = press("retry", "", "Try again", async () => { retry.disabled = true; try { await chats.retry(chat.id); } finally { retry.disabled = false; } });
    box.append(retry, other, inline(first(error), el("span")));
    if (about(error)) {
      const more = el("details");
      more.append(el("summary", "", "Details"), el("pre", "", about(error)));
      box.append(more);
    }
    return box;
  }
  function draw() {
    all = turnsOf(chat, more.from(chat));
    if (asking && (chat.messages.length > asking.after || chat.running)) asking = null;
    if (asking) all.push(asking.turn);
    if (at !== null && at >= latest()) at = null;
    if (at === null) news = false; else if (chat.running) news = true;
    const i = at ?? latest(), t = all[i], here = at === null && !asking ? chat.error : null;
    if (on !== undefined && on !== i) places.set(on, scroll.scrollTop);
    root.classList.toggle("fresh", !t && !!more.fresh);
    put("bar", [!t, more.barKey()], () => t ? more.bar() : []);
    put("asked", [i, t?.head, t?.by, t?.sides, t?.quotes, t && titleOf(t)], () => t ? asked(t, more.openSide, toQuote) : []);
    put("sent", [i, t?.pictures, t?.files], () => t ? sent(t) : []);
    put("did", [i, t?.steps, t?.running, t?.stopped, t?.failed, t?.hidden && all.findLast(x => x.room)?.room, t?.answer.length, t?.times.at(-1)], () => t ? did(t, i) : []);
    put("answer", [i, t?.answer, !t?.answer.length && t?.steps, t?.running, t?.writing, t?.stopped, t?.waits, here, all.slice(i + 1).find(x => x.asks.length)?.asks[0], more.emptyKey()], () => [...(t ? answer(t, i) : more.empty()),
      ...(here ? [failed(here)] : [])]);
    put("news", [at === null, news, all.at(-1)?.running, t && titleOf(all.at(-1)), chat.error, all.at(-1)?.stopped], () => at === null ? [] : latestNews(chat.error));
    turns.draw(all, i);
    if (on !== i) scroll.scrollTop = places.get(i) ?? 0;       // each turn is where the user left it
    else if (top !== t?.answer[0]?.key && t?.answer.length && !t.before.length) scroll.scrollTop = 0;       // a new answer is read from its start. One that comes later is under what the user reads
    on = i; top = t?.answer[0]?.key;
    more.drawn?.(all, i, part("answer"), drawn.answer);
    put("queue", chat.waiting, () => chat.waiting.filter(m => m.role === "user").map(queued));
    part("stop").hidden = !chat.running && !chat.background.length;
    const s = chat.stats;
    part("stats").textContent = more.stats && s.steps ? `${s.steps} steps · ${s.tokens_in.toLocaleString()} tokens in, ${s.tokens_cached.toLocaleString()} of them remembered · ${s.tokens_out.toLocaleString()} out · ${s.seconds}s of model time` : "";
  }

  const below = () => { part("below").hidden = scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight < 40; };       // if there is more to read
  scroll.addEventListener("scroll", below);
  const sizes = new ResizeObserver(below);
  for (const x of [scroll, scroll.firstElementChild]) sizes.observe(x);
  part("below").onclick = () => scroll.scrollBy({ top: scroll.clientHeight * 0.85, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });

  if (more.keep) { box.value = sessionStorage[more.keep] ?? ""; fit(); }      // what was not sent yet when the page or this view loaded again
  box.oninput = fit;
  box.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("form", root).requestSubmit(); } };
  $("form", root).onsubmit = e => {
    e.preventDefault();
    const text = box.value.trim();
    if (sending || !text && !files.length && !aside) return;
    const about = quote;
    box.value = ""; fit(); cite(null); send(text, files, aside, about);
  };
  async function send(text, sent, side, about = null) {
    const back = at, name = first(text) || sent.map(f => f.file.name).join(", ") || fromSide(side.asked);
    at = null; turns.show(false);
    if (!chat.running) asking = { after: chat.messages.length, turn: { asks: [text], head: text, name, quotes: about ? [about] : [], pictures: sent.filter(f => f.src).map(f => ({ path: f.file.name, src: f.src })), files: sent.filter(f => !f.src).map(f => f.file.name), sides: [], times: [], steps: [], before: [], answer: [], running: true } };      // a clean screen at once
    draw();
    sending = sent.length > 0; field.classList.toggle("sending", sending);
    try { await more.send(text, sent.map(f => f.file), [...(side ? [{ chat: side.id }] : []), ...(about ? [about] : [])]); for (const f of sent) drop(f); if (side && side === aside) bring(null); } catch { asking = null; at = back; draw(); if (text) { box.value = box.value || text; fit(); if (about && !quote) cite(about); } part("stats").textContent = "That was not sent. Try again."; }
    sending = false; field.classList.remove("sending");
  }
  function bring(side) {       // what came out of a side question goes with the next message
    aside?.box.remove(); aside = side;
    if (!side) return;
    const x = press("", icon("x"), "", () => { bring(null); box.focus(); });
    side.box = fileBox(fromSide(side.asked)); $("use", side.box).setAttribute("href", "#i-ask");
    x.title = x.ariaLabel = "Leave out the side question"; side.box.append(x); chosen.prepend(side.box);
  }
  function cite(words) {       // what the next message is about
    quote = words; quoting.replaceChildren();
    if (!words) return;
    const x = press("quiet", icon("x"), "", () => { cite(null); box.focus(); });
    x.title = x.ariaLabel = "Leave out the quote";
    quoting.append(el("span", "", words.quote), x);
  }
  const toQuote = q => { const n = all.findIndex(t => t.times.includes(q.time)); if (n >= 0) go(n, first(q.quote).toLowerCase().replace(/\s+/g, " ")); };
  function drop(f) {
    files = files.filter(x => x !== f); f.box.remove();
    if (f.src) URL.revokeObjectURL(f.src);
  }
  function attach(all) {
    for (const file of all) {
      if (file.size > MOST) { part("stats").textContent = `${file.name} is too large. A file can have up to ${MOST / 1e6} MB.`; continue; }
      const src = /^image\//.test(file.type) && URL.createObjectURL(file), f = { file, src, box: fileBox(file.name, src) }, x = press("", icon("x"), "", () => { drop(f); box.focus(); });
      if (src) f.box.firstChild.onerror = () => f.box.replaceChildren(...fileBox(file.name).childNodes, x);        // not every browser can show every kind
      x.title = x.ariaLabel = `Leave out ${file.name}`;
      f.box.append(x); files = [...files, f]; chosen.append(f.box);
    }
    box.focus();
  }
  $(".attach", root).onclick = () => { const pick = Object.assign(el("input"), { type: "file", multiple: true, onchange: () => attach(pick.files) }); pick.click(); };
  box.onpaste = e => { if (e.clipboardData.files.length && !e.clipboardData.getData("text/plain")) { e.preventDefault(); attach(e.clipboardData.files); } };      // what is copied in a document can be text and a picture of it
  root.addEventListener("drop", e => {
    const dirs = [...e.dataTransfer.items].map(i => i.webkitGetAsEntry?.()?.isDirectory);
    attach([...e.dataTransfer.files].filter((_, n) => !dirs[n]));
    if (dirs.includes(true)) part("stats").textContent = "A folder cannot be sent. Make a zip file of it first.";
  });
  part("stop").onclick = () => chat.id && chats.stop(chat.id);
  root.addEventListener("toggle", e => { const key = e.target.dataset?.key; if (key) opened[e.target.open ? "add" : "delete"](key); }, true);
  function keys(e) {       // Alt with the up or down arrow goes a turn back or on. Escape closes the timeline, or comes back to the latest turn.
    const by = e.altKey && !e.shiftKey && !e.ctrlKey && !e.metaKey && { ArrowUp: -1, ArrowDown: 1 }[e.key];
    if (by && !e.target.value) { e.preventDefault(); if (all.length) go((at ?? latest()) + by); }      // in a text, they go through that
    else if (e.key === "Escape" && (turns.shown() || at !== null)) { e.preventDefault(); go(turns.shown() ? at : null); }
  }
  root.addEventListener("keydown", keys);
  return {
    box, fit, draw, go, keys, bring, cite,
    tell: side => send("", [], side),
    seek: (time, words) => { wanted = { time, words }; reach(); },        // goes to a message, and shows where the words are. It can come later with the chat
    find: show,         // moves to something in the turn, and shows where it is
    show(now) { if (now.id !== chat.id) { bring(null); cite(null); at = asking = wanted = null; on = undefined; turns.show(false); places.clear(); opened.clear(); } chat = now; draw(); reach(); },
    on: () => at ?? latest(),
    time: () => all[at ?? latest()]?.times.at(-1),       // of the last message in the turn on the screen
    turns: () => all,
  };
}
