// The page of the chat: the main chat, and beside it a side question or an older turn. chat.html loads this one, and it loads the rest.
import { NONE, pane } from "./pane.js";
import { $, el, icon, press, tight } from "./parts.js";
import { about } from "./about.js";
import { picker } from "./picker.js";
import { thinking } from "./thinking.js";
import { added, answerOf, asked, copyAnswer, said, sent, sideText, titleOf } from "./turns.js";

const IDEAS = ["Make me a shopping list", "Show me this week's weather", "Make it look warm and cozy"];

function welcome() {
  const all = el("div", "welcome"), ideas = el("div", "ideas");
  all.innerHTML = icon("logo", "") + "<h1>Novum is yours. What should it be?</h1><p>Just ask for what you want, and it makes it for you. Add an app, change how it looks, or even rework this chat.</p>";
  ideas.append(...IDEAS.map(text => press("", "", text, () => { main.box.value = text; main.fit(); main.box.focus(); })));
  all.append(ideas);
  return [all];
}

// An older turn, open beside the chat. There is one at a time, in the place where a side question is too.
let besideTurn = null, besideDrawn;
function openBeside(n) {
  document.body.classList.remove("aside"); document.body.classList.add("beside");
  besideTurn = n; besideDrawn = null;
  if (main.on() === n) main.go(null); else main.draw();
  $("#beside .scroll").scrollTop = 0;
}
function closeBeside() { besideTurn = null; document.body.classList.remove("beside"); main.box.focus(); }
function drawBeside(all) {
  if (besideTurn === null) return;
  const t = all[besideTurn], key = t && JSON.stringify([t.asks, t.answer]), put = (name, ...what) => $("#beside ." + name).replaceChildren(...what);
  if (!t) { closeBeside(); return; }       // the chat was made shorter
  if (besideDrawn === key) return;
  besideDrawn = key;
  const close = press("quiet", icon("x"), "", closeBeside), after = el("div", "after");
  close.title = close.ariaLabel = "Close what is beside the chat";
  after.append(copyAnswer(t));
  put("asked", ...asked(t, showSide)); put("bar", close); put("sent", ...sent(t)); put("answer", ...t.steps.filter(s => s.kind === "added").map(s => added(s, showSide)), ...answerOf(t), after);
}

// The side questions of the open chat. Each is a chat of its own that goes on from this one, so the agent knows what "this" is.
let open, sides = [], sideId = null, topic = {};       // sideId: the side question in the panel, or null for one not asked yet. topic: what that will be about, as {words, time}
const got = new Map(), narrow = matchMedia("(max-width: 44rem)");
const main = pane($("#main"), {
  placeholder: "Ask for anything", label: "Message", keep: "draft", fresh: true, stats: true, from: () => 0, empty: welcome, emptyKey: () => 0, after: () => [],
  send: (text, files, attached) => chats.send(text, open, files, attached),
  barKey: () => sides.map(s => [s.id, s.running]),
  bar: () => {
    const b = press(sides.length ? "quiet" : "quiet idle", sides.some(s => s.running) ? '<i class="spin"></i>' : icon("ask"), sides.length ? String(sides.length) : "", () => showSide(sides.at(-1)?.id ?? null));
    b.title = b.ariaLabel = sides.length ? "Side questions" : "Ask a side question";
    return [b];
  },
  beside: openBeside, openSide: showSide, asides: (n, all) => sides.filter(s => placeOf(s, all) === n),
  missed: (n, words) => {        // it was not in the turn, so it can be in one of its side questions
    const t = main.turns()[n], s = sides.find(s => placeOf(s, main.turns()) === n && sideText(s).toLowerCase().includes(words));
    if (s && ![titleOf(t), ...t.asks, said(t)].some(x => x.toLowerCase().replace(/\s+/g, " ").includes(words))) showSide(s.id);
  },
  drawn: (all, i, root, text) => { drawBeside(all); underline(all, i, root, text); },
});
function placeOf(s, all) {       // the turn that a side question is about
  const near = s.about ? all.findIndex(t => t.times.includes(s.about)) : -1, words = tight(s.words);
  return near >= 0 ? near : all.findLastIndex(t => t.start < s.at && (!words || tight(said(t)).includes(words)));
}
let underlined;
function underline(all, i, root, text) {       // the words that side questions are about have a dotted line, and open them
  const here = [...sides, ...(document.body.classList.contains("aside") && !sideId && topic.words ? [{ id: "", words: topic.words, about: topic.time, at: Infinity }] : [])].filter(s => s.words && placeOf(s, all) === i);
  const key = JSON.stringify([i, here.map(s => [s.id, s.words]), text]), now = document.body.classList.contains("aside") ? sideId ?? "" : null;
  if (underlined !== key) {
    underlined = key;
    for (const u of root.querySelectorAll(".words")) { const p = u.parentNode; u.replaceWith(...u.childNodes); p.normalize(); }
    for (const s of here) mark(root, s);
  }
  for (const u of root.querySelectorAll(".words")) u.classList.toggle("on", u.dataset.side === now);
}
function mark(root, side) {        // also when the words go through bold text, or from one line to the next
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, n => n.parentElement.closest("button, .after, .error") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT), places = [];
  let text = "";
  while (walk.nextNode()) [...walk.currentNode.data].reduce((at, c) => { if (c.trim()) for (const x of c.split("")) { places.push([walk.currentNode, at++]); text += x; } else at += c.length; return at; }, 0);
  const words = tight(side.words), from = text.indexOf(words), parts = new Map();
  if (from < 0) return;
  for (const [node, at] of places.slice(from, from + words.length)) parts.set(node, [parts.get(node)?.[0] ?? at, at + 1]);
  let n = 0;
  for (const [node, [start, end]] of parts) {
    const part = start ? node.splitText(start) : node, u = el("span", "words");
    if (end - start < part.length) part.splitText(end - start);
    u.dataset.side = side.id; u.title = "Open the side question";
    u.onclick = e => { if (side.id && getSelection().isCollapsed && !e.target.closest("a")) { e.stopPropagation(); showSide(side.id); } };
    if (!n++ && side.id) { u.tabIndex = 0; u.role = "button"; u.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); showSide(side.id); } }; }
    part.replaceWith(u); u.append(part);
  }
}
const side = pane($("#side"), {
  placeholder: "Ask a side question", label: "Side question", from: chat => chat.messages.findLastIndex(m => m.event === "side") + 1, barKey: () => 0, bar: () => [],
  emptyKey: () => 0, empty: () => [],
  after: () => [press("quiet", icon("back"), "Tell the main chat", () => pass(main.tell)), press("quiet", icon("plus"), "Add to my message", () => pass(main.bring))],
  send: async (text, files) => {
    if (sideId) return chats.send(text, sideId, files);
    sideId = await chats.side(text, open, files, topic);
    again();
  },
});
function pass(to) {       // what came out of the side question goes to the main chat: at once, or with the next message
  to({ id: sideId, asked: sides.find(s => s.id === sideId)?.talk[0]?.asked ?? "" });
  if (narrow.matches) hideSide();
  main.box.focus();
}
function head() {
  const n = sides.findIndex(s => s.id === sideId), others = sides.length > (sideId ? 1 : 0);     // the arrows show only when there is another one to go to
  $("#side .where").textContent = !others ? "" : sideId ? `${n + 1} of ${sides.length}` : "New";
  $("#before").hidden = $("#after").hidden = !others;
  $("#before").disabled = n === 0;
  $("#after").disabled = !sideId || n === sides.length - 1;
  const words = (sideId ? sides[n]?.words : topic.words) ?? "";
  if (words || !sideId || n >= 0) $("#about").hidden = !words;       // one that was just asked is not in the list yet
  if (words) $("#about").textContent = `“${words}”`;
}
function toWords() {
  const n = placeOf(sides.find(s => s.id === sideId) ?? { words: topic.words, about: topic.time, at: Infinity }, main.turns());
  if (n < 0) return;
  if (narrow.matches) hideSide();       // it is over the main chat then
  if (n !== main.on()) main.go(n);
  const words = $(`#main .words[data-side="${sideId ?? ""}"]`);
  if (words) main.find(words);
}
function showSide(id, words = "") {
  sideId = id; topic = { words, time: main.time() }; besideTurn = null;
  document.body.classList.remove("beside"); document.body.classList.add("aside");
  side.show(got.get(id) ?? { ...NONE, id: id ?? "" });
  head(); main.draw(); again();
  side.box.focus();
}
function hideSide() { document.body.classList.remove("aside"); main.draw(); main.box.focus(); }
const step = by => showSide(sides[(sideId ? sides.findIndex(s => s.id === sideId) : sides.length) + by]?.id ?? null);
$("#before").onclick = () => step(-1);
$("#after").onclick = () => step(1);
$("#another").onclick = () => showSide(null);
$("#close").onclick = hideSide;
$("#about").onclick = toWords;
$("#side").addEventListener("keydown", e => { if (e.key === "Escape" && !e.defaultPrevented) hideSide(); });
addEventListener("keydown", e => {       // also when nothing has the focus, such as after a click on the text
  if (!e.defaultPrevented && !$("#main").contains(e.target)) main.keys(e);
  if (e.key === "Escape" && !e.defaultPrevented && besideTurn !== null) { e.preventDefault(); closeBeside(); }
});

const pick = picker($("#main .model"), main), [can, ask] = about($("#main .can"), thinking($("#main .thinking"), main));
let answers = "", watched = false, unseen = "";       // what answers, if the user sees this view, and the open chat if it finished and they have not seen that
const look = () => { if (watched && unseen) chats.seen(unseen).catch(() => {}); };
function toPlace() {    // goes to where the link says, such as one from History. Nothing can be moved to in a view that is not on the page yet
  const place = chats.place();
  if (!place || !watched || place.chat !== open) return;
  const { id, time, words } = place;
  chats.arrived();
  if (id !== open) showSide(id); else if (narrow.matches && document.body.classList.contains("aside")) hideSide();       // it is over the main chat then
  if (time) (id === open ? main : side).seek(time, words.split(" "));
}
addEventListener("hashchange", toPlace);
novum.seen(yes => { watched = yes; look(); toPlace(); });
chats.follow(chat => {
  const other = open !== chat.id, picked = other && open !== undefined;      // not when this view has just loaded, the user may be typing somewhere else
  if (other) { open = chat.id; sideId = besideTurn = null; topic = {}; document.body.classList.remove("aside", "beside"); }
  const { title, unseen: fresh, ...model } = chat.about, now = JSON.stringify(model);
  if (now !== answers) { answers = now; pick(model); can(model); }
  sides = chat.sides; head();
  main.show(chat);
  unseen = fresh && !chat.running ? chat.id : ""; look();
  if (chat.id && !chat.running) ask();        // some models say only after their first answer how much they read
  if (picked) main.box.focus();
  toPlace();
});
const again = chats.follow(chat => { got.set(chat.id, chat); if (chat.id === sideId) side.show(chat); }, () => document.body.classList.contains("aside") ? sideId : null);

// Files can be dropped anywhere on a chat. Without this, the browser would open them in place of it.
for (const kind of ["dragenter", "dragover", "dragleave", "drop"]) addEventListener(kind, e => {
  if (!e.dataTransfer?.types.includes("Files")) return;
  e.preventDefault();
  const over = kind !== "drop" && !(kind === "dragleave" && !e.relatedTarget) && e.target.closest?.(".pane");
  for (const p of document.querySelectorAll(".pane")) p.classList.toggle("drop", p === over);
});

// Words the user selects in the chat can be quoted in the next message, or asked about on the side
const picked = $("#picked");
let down = false;
function offer() {
  const sel = getSelection(), inside = node => node && [$("#main .scroll"), $("#main .top")].some(x => x.contains(node));
  picked.hidden = down || !open || sel.isCollapsed || !sel.toString().trim() || !inside(sel.anchorNode) || !inside(sel.focusNode);
  if (picked.hidden) return;
  const at = sel.getRangeAt(0).getBoundingClientRect();
  picked.style.left = Math.max(8, Math.min(at.right - picked.offsetWidth / 2, innerWidth - picked.offsetWidth - 8)) + "px";
  picked.style.top = Math.max(8, Math.min(at.bottom + 6, innerHeight - picked.offsetHeight - 8)) + "px";
}
document.addEventListener("selectionchange", offer);
addEventListener("pointerdown", e => { down = !picked.contains(e.target); offer(); });
addEventListener("pointerup", () => { down = false; setTimeout(offer); });
$("#main .scroll").addEventListener("scroll", offer);
picked.onmousedown = e => e.preventDefault();      // the selection stays
function take() {
  const words = getSelection().toString().trim().slice(0, 1000);
  getSelection().removeAllRanges();
  return words;
}
$("#ask").onclick = () => showSide(null, take());
$("#quote").onclick = () => {
  const said = !!getSelection().anchorNode.parentElement.closest(".assistant");
  main.cite({ quote: take(), time: main.time(), said });
  main.box.focus();
};
