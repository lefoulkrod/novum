import { el, icon, press } from "./parts.js";
import { answerOf, said, sender, sideText, titleOf } from "./turns.js";

// The way to the other turns of a chat: the marks beside the text, and the timeline with search. go(turn, words) shows one, and beside(turn) opens one beside the chat.
// asides(turn, turns) gives its side questions, which are counted and searched too.
export function way(stage, go, beside, asides = () => []) {
  const rail = el("nav", "rail"), marks = el("div", "marks"), peek = el("div", "peek"), line = el("div", "line"), find = el("input"), rows = el("div", "rows");
  const button = press("quiet", icon("line"), "", () => show(!shown)), under = [...stage.children];
  let all = [], i = 0, shown = false, leaving, drawn;
  rail.ariaLabel = "Turns"; rail.append(button, marks); peek.hidden = true;
  find.type = "search"; find.placeholder = find.ariaLabel = "Find in this chat";
  const field = el("div", "find"); field.append(el("div")); field.firstChild.append(find);
  line.append(field, rows); stage.append(rail, peek);

  const at = (list, n) => [...list.children].find(x => x.dataset.n === String(n));
  const inside = (list, x) => { if (x && (x.offsetTop < list.scrollTop || x.offsetTop + x.offsetHeight > list.scrollTop + list.clientHeight)) list.scrollTop = x.offsetTop - (list.clientHeight - x.offsetHeight) / 2; };
  const light = n => { for (const list of [marks, rows]) for (const x of list.children) x.classList.toggle("lit", x.dataset.n === String(n)); };
  const leave = () => { clearTimeout(leaving); leaving = setTimeout(hide, 260); };       // time to get to what it shows
  function hide() { clearTimeout(leaving); peek.hidden = true; light(null); }
  function point(n) {
    hide(); light(n);
    if (shown) { inside(rows, at(rows, n)); return; }
    const t = all[n];
    if (n === i || !t) return;
    const what = el("div", "what"), body = el("div", "body");
    what.append(el("b", "", titleOf(t)), ...(beside && t.answer.length ? [press("quiet", icon("beside"), "Open beside", () => { hide(); beside(n); })] : []));
    body.append(...(t.answer.length ? answerOf(t) : [state(t)]));
    peek.replaceChildren(what, body); peek.hidden = false;
    const mark = at(marks, n).getBoundingClientRect(), all_ = stage.getBoundingClientRect();
    peek.style.right = all_.right - mark.left - 2 + "px";
    peek.style.top = Math.max(8, Math.min(mark.top - all_.top + mark.height / 2 - 40, all_.height - peek.offsetHeight - 8)) + "px";
  }
  peek.onpointerenter = () => clearTimeout(leaving); peek.onpointerleave = leave;

  const state = t => t.running ? "Working" : t.stopped ? "Stopped" : t.notice ? "" : "No answer";
  const flat = t => t.flat ??= said(t).replace(/^ *(```|~~~).*$/gm, "").replace(/^\|[-:| ]+\|$/gm, "").replace(/\|/g, " ").replace(/^\s*#+ (.*)$/gm, "$1.").replace(/^\s*[-*>] /gm, "").replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/[*`]/g, "").replace(/\s+/g, " ").trim();      // an answer without its signs, in one line
  const aside = n => asides(n, all).map(sideText).join(" ");
  function excerpt(t, words, n_) {       // the start of an answer, or where the words are in it, in what was asked or in a side question
    const asks = t.asks.join(" ").replace(/\s+/g, " "), text = [flat(t), asks, ...(words ? [aside(n_)] : [])].find(x => words && x.toLowerCase().includes(words)) ?? (flat(t) || state(t)), out = el("span");
    const n = words && !titleOf(t).toLowerCase().includes(words) || text !== asks ? text.toLowerCase().indexOf(words || "\n") : -1, from = n > 40 ? text.indexOf(" ", n - 34) + 1 : 0;
    if (n < 0) out.append((text === asks ? flat(t) || state(t) : text).slice(0, 220));
    else out.append((from ? "… " : "") + text.slice(from, n), el("mark", "", text.slice(n, n + words.length)), text.slice(n + words.length, n + 180));
    return out;
  }
  function list() {
    const words = find.value.trim().toLowerCase().replace(/\s+/g, " "), place = rows.scrollTop;
    rows.replaceChildren(...all.flatMap((t, n) => {
      if (words && ![titleOf(t), t.asks.join(" ").replace(/\s+/g, " "), flat(t), aside(n)].some(x => x.toLowerCase().includes(words))) return [];
      const row = el("div", "row" + (n === i ? " on" : "")), name = el("div", "name"), count = asides(n, all).length, small = el("small");
      name.append(el("b", "", titleOf(t)));
      if (t.by) { const [drawing, who] = sender(t.by), by = el("small", "from"); by.innerHTML = icon(drawing); by.append(who); name.append(by); }
      if (count) { small.innerHTML = icon("ask"); small.append(count); small.title = count === 1 ? "1 side question" : `${count} side questions`; name.append(small); }
      row.append(el("i", "", n + 1), press("", "", [name, excerpt(t, words, n)], () => go(n, words)),
        ...(beside && n !== i && t.answer.length ? [press("beside", icon("beside"), "Open beside", () => { show(false); beside(n); })] : []));
      row.dataset.n = n; row.onpointerenter = () => light(n); row.onpointerleave = () => light(null);
      return [row];
    }));
    if (!rows.childElementCount) rows.append(el("p", "none", "Nothing in this chat has those words."));
    rows.scrollTop = place;
  }
  function show(yes) {
    if (shown === yes) return;
    shown = yes; hide(); button.classList.toggle("on", yes); button.ariaExpanded = yes;
    for (const x of under) x.inert = yes;
    if (!yes) { line.remove(); return; }
    find.value = ""; stage.append(line); list(); find.focus({ preventScroll: true });
    inside(rows, at(rows, i));       // the turn it was opened from is in the middle
  }
  find.oninput = () => { rows.scrollTop = 0; list(); };
  line.onkeydown = e => {
    const every = [...rows.querySelectorAll("button:not(.beside)")], n = every.indexOf(document.activeElement), to = !e.altKey && { ArrowDown: n + 1, ArrowUp: n - 1 }[e.key];
    if (typeof to === "number") { e.preventDefault(); (to < 0 ? find : every[Math.min(to, every.length - 1)])?.focus(); }
    else if (e.key === "Enter" && e.target === find && !e.isComposing) { e.preventDefault(); if (find.value.trim()) every[0]?.click(); }      // it must not go on to the box, which has the focus then
  };
  return {
    shown: () => shown, show,
    draw(now, n) {
      if (n !== i || now.length < all.length) hide();
      all = now; i = n;
      const many = all.length > 1 ? all.length : 0, key = JSON.stringify([i, all.map(t => [titleOf(t), t.waits, t.running ? "" : said(t).length]), all.map((_, n) => asides(n, all).length)]);      // not each word while it writes, because the user may be about to click a row
      rail.hidden = !many;
      if (!many) show(false);
      while (marks.childElementCount > many) marks.lastChild.remove();
      for (let k = marks.childElementCount; k < many; k++) {
        const m = press("", "", "", () => go(k));
        m.dataset.n = k; m.tabIndex = -1; m.onpointerenter = () => point(k); m.onpointerleave = leave;       // with the keyboard, Alt and the arrows or the timeline
        marks.append(m);
      }
      if (drawn === key) return;
      drawn = key;
      [...marks.children].forEach((m, k) => { m.className = (k === i ? "on" : "") + (all[k].running || all[k].waits ? " busy" : ""); m.ariaLabel = titleOf(all[k]); m.ariaCurrent = k === i ? "true" : null; });
      button.title = button.ariaLabel = `${i + 1} of ${all.length}. See them all`;
      inside(marks, marks.children[i]);
      if (shown) list();
    },
  };
}
