import { $, copy, el, icon, press } from "./parts.js";

// Markdown, the parts a model writes. It is made as elements and never as HTML, so nothing in a message can run.
// A picture on the web becomes a link: one that loads by itself could carry what the agent knows to another computer. One on the agent's computer is a place
// for it, which turns.js fills. [Name](novum:App/view) opens a view, and a block of code called answers has a button for each line. prompt.md tells the agent.
const FENCE = /^ {0,3}(`{3,}|~{3,})\s*([^\s`]*)[^`]*$/, HEAD = /^ {0,3}(#{1,6})\s+(.*?)(\s+#+)?\s*$/, RULE = /^ {0,3}([-*_])(\s*\1){2,}\s*$/,
  QUOTE = /^ {0,3}> ?/, ITEM = /^( *)([-*+]|\d{1,9}[.)])( +|$)(.*)/, TASK = /^\[([ xX])\] +/;
const INLINE = new RegExp([
  /\\(?<sign>[!-\/:-@\[-`{-~])/,                                    // \* is a star and nothing more
  /(?<ticks>`+)(?!`)(?<code>[\s\S]*?[^`])\k<ticks>(?!`)/,
  /!\[(?<shows>[^\]]*)\]\(\s*<?(?<path>(?:file:\/\/)?[^<>()\n:"]+\.(?:png|jpe?g|gif|webp|svg|avif))>?(?:\s+"[^"]*")?\s*\)/,       // the same as SHOWN in chats/_chats.py
  /\[(?<opens>[^\[\]]+)\]\(\s*<?novum:(?<view>[^<>()\n]+?)>?\s*\)/,
  /!?\[(?<label>(?:\\.|[^\[\]\\])*)\]\(\s*<?(?<to>[^\s<>()]*(?:\([^\s<>()]*\)[^\s<>()]*)*)>?(?:\s+"[^"]*")?\s*\)/,
  /<(?<angle>(?:https?:\/\/|mailto:)[^\s<>]+)>/,
  /(?<bare>\bhttps?:\/\/[^\s<>]*[^\s<>.,;:!?"'()\[\]*_~`])/,
  /\*\*(?!\s)(?<bold>[\s\S]+?)(?<!\s)\*\*(?!\*)/,
  /(?<![\w_])__(?!\s)(?<bold2>[\s\S]+?)(?<!\s)__(?![\w_])/,         // not in the middle of a word: a_b_c stays as it is
  /\*(?![\s*])(?<slant>[^*]+?)(?<!\s)\*(?!\*)/,
  /(?<![\w_])_(?![\s_])(?<slant2>[^_]+?)(?<!\s)_(?![\w_])/,
  /~~(?!\s)(?<struck>[\s\S]+?)(?<!\s)~~/,
  /(?<br><br\s*\/?>)/,
].map(r => r.source).join("|"), "gi");

function link(to, label, linked) {      // without a label the address is the text. Nothing links inside a link.
  const ok = !linked && /^(https?:\/\/|mailto:)/i.test(to), a = el(ok ? "a" : "span", "", label === undefined ? to.replace(/^mailto:/i, "") : "");
  if (ok) Object.assign(a, { href: to, target: "_blank", rel: "noopener noreferrer" });
  return label === undefined ? a : inline(label || to, a, true);
}
function opener(name, to, card) {       // opens a view, unless it was deleted
  let view = to.replace(/^\/+/, "");
  try { view = decodeURIComponent(view); } catch { /* it has a % of its own */ }
  if (!view.includes("/")) view += "/main";
  const say = el("small", "", card ? "Open" : ""), b = press(card ? "opens card" : "opens", card ? icon("app") : "", [el("b", "", name), say], async () => {
    if (await chats.view(view) === false) { b.disabled = true; say.textContent = card ? "Not there any more" : " (not there any more)"; }
  });
  b.title = `Open ${name}`;
  return b;
}
function place(path, about) {
  const box = el("figure", "shown");
  box.dataset.path = path; box.append(el("figcaption", "", about || path.split("/").pop()));
  return box;
}
const CARD = /^\s*\[([^\[\]]+)\]\(\s*<?novum:([^<>()\n]+?)>?\s*\)\s*$/;
export function inline(text, into, linked) {
  let at = 0;
  for (const m of text.matchAll(INLINE)) {
    const g = m.groups, to = g.to ?? g.angle ?? g.bare, strong = g.bold ?? g.bold2, inner = strong ?? g.struck ?? g.slant ?? g.slant2;
    into.append(text.slice(at, m.index), g.sign ?? (g.br ? "\n"
      : g.code !== undefined ? el("code", "", g.code.replace(/^ ([\s\S]*\S[\s\S]*) $/, "$1"))
      : g.path !== undefined ? place(g.path, g.shows)
      : g.view !== undefined ? opener(g.opens, g.view)
      : to !== undefined ? link(to, g.label, linked)
      : inline(inner, el(strong !== undefined ? "strong" : g.struck !== undefined ? "s" : "em"), linked)));
    at = m.index + m[0].length;
  }
  into.append(text.slice(at));
  return into;
}
function blocks(lines, into, level = 0) {      // past 20 levels, quotes and lists stay text: no real message goes that deep, and a broken one must not stop the chat
  const deep = l => l.search(/\S/);
  const cells = l => l.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map(c => c.trim().replace(/\\\|/g, "|"));
  const table = i => lines[i].includes("|") && i + 1 < lines.length && cells(lines[i + 1]).length === cells(lines[i]).length && cells(lines[i + 1]).every(c => /^:?-+:?$/.test(c));
  const starts = i => [FENCE, HEAD, RULE, QUOTE, ITEM].some(r => r.test(lines[i])) || table(i);
  for (let i = 0; i < lines.length;) {
    const line = lines[i]; let m;
    if (!line.trim()) i++;
    else if (m = line.match(FENCE)) {       // code, to the line that closes it, or to the end while the model is still writing
      const body = [], shut = new RegExp(`^ {0,3}${m[1][0]}{${m[1].length},}\\s*$`), pre = el("pre"), box = into.appendChild(el("div", "code"));
      for (i++; i < lines.length && !shut.test(lines[i]); i++) body.push(lines[i]);
      i++;
      if (m[2].toLowerCase() === "answers") {      // the chat they are in turns them on
        const all = body.map(l => l.replace(/^\s*([-*+]|\d+[.)])\s+/, "").trim()).filter(Boolean).map(l => Object.assign(press("", "", l), { disabled: true }));
        box.className = "answers"; box.append(...all);
        continue;
      }
      if (m[2]) pre.dataset.label = m[2];
      pre.append(el("code", "", body.join("\n")));
      box.append(pre, copy("Copy the code", b => $("code", b.parentElement).textContent));      // what it shows then, because the model may still be writing it
    } else if (m = line.match(HEAD)) { inline(m[2], into.appendChild(el("h" + m[1].length))); i++; }
    else if (RULE.test(line)) { into.append(el("hr")); i++; }
    else if (level < 20 && QUOTE.test(line)) {
      const inner = [];
      for (; i < lines.length && QUOTE.test(lines[i]); i++) inner.push(lines[i].replace(QUOTE, ""));
      blocks(inner, into.appendChild(el("blockquote")), level + 1);
    } else if (table(i)) {
      const t = el("table"), sides = cells(lines[i + 1]).map(c => c.endsWith(":") ? c.startsWith(":") ? "center" : "right" : "");
      const row = (l, tag, to) => { const r = to.insertRow(); cells(l).slice(0, sides.length).forEach((c, n) => inline(c, r.appendChild(el(tag))).style.textAlign = sides[n]); };
      row(line, "th", t.createTHead());
      for (i += 2, t.createTBody(); i < lines.length && lines[i].includes("|"); i++) row(lines[i], "td", t.tBodies[0]);
      into.appendChild(el("div", "wide")).append(t);
    } else if (level < 20 && (m = line.match(ITEM))) {
      const numbered = /\d/.test(m[2]), list = into.appendChild(el(numbered ? "ol" : "ul"));
      if (numbered) list.start = parseInt(m[2]);
      for (let n; i < lines.length && (n = lines[i].match(ITEM)) && n[1].length === m[1].length && /\d/.test(n[2]) === numbered && !RULE.test(lines[i]);) {
        const own = [n[4]], under = new RegExp(`^ {0,${n[1].length + n[2].length + 1}}`), li = list.appendChild(el("li")), task = n[4].match(TASK);
        for (i++; i < lines.length && (!lines[i].trim() || deep(lines[i]) > n[1].length); i++) own.push(lines[i].replace(under, ""));     // what is under the item is in it
        if (task) {
          own[0] = n[4].slice(task[0].length); li.className = "task";
          li.append(Object.assign(el("input"), { type: "checkbox", defaultChecked: task[1] !== " ", disabled: true }));
        }
        blocks(own, li, level + 1);
      }
    } else {
      const text = [line.trim()];
      for (i++; i < lines.length && lines[i].trim() && !starts(i); i++) text.push(lines[i].trim());
      const cards = text.map(l => l.match(CARD));
      if (cards.every(Boolean)) into.append(...cards.map(c => opener(c[1], c[2], true)));       // on a line of its own
      else inline(text.join("\n"), into.appendChild(el("p")));
    }
  }
  return into;
}

export const markdown = text => blocks(String(text).replace(/\r\n?/g, "\n").split("\n"), el("div", "assistant"));
