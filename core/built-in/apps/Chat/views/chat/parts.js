// Small things that the other files use.
export const $ = (s, at = document) => at.querySelector(s);
export const el = (tag, cls, text) => Object.assign(document.createElement(tag), { className: cls || "", textContent: text ?? "" });
export const icon = (name, cls = "icon") => `<svg class="${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;     // the drawings are at the top of the page
export const press = (cls, drawing, text, act) => {        // a button with a drawing and words
  const b = el("button", cls);
  b.type = "button"; b.innerHTML = drawing; b.append(...[text].flat()); b.onclick = act;
  return b;
};
export const copy = (what, text, words) => {       // a button that copies what text() gives, and says so for a moment. words: if it has any besides its drawing
  const say = (drawing, said) => { b.innerHTML = icon(drawing); b.append(words ? said : ""); b.title = b.ariaLabel = said === "Copy" ? what : said; b.classList.toggle("done", said !== "Copy"); };
  const b = press("quiet", "", "", async () => {
    try { await navigator.clipboard.writeText(text(b)); say("check", "Copied"); } catch { say("x", "Not copied"); }
    clearTimeout(b.timer); b.timer = setTimeout(say, 1500, "copy", "Copy");
  });
  say("copy", "Copy");
  return b;
};
export const first = text => String(text ?? "").trim().split("\n")[0];
export const fileName = path => path.split("/").pop();
export const tight = text => text.replace(/\s+/g, "");
export const fileBox = (name, src) => {       // a picture or a file, small
  const box = el("div", "file" + (src ? " picture" : ""));
  box.title = name;
  if (src) box.append(Object.assign(el("img"), { src, alt: name })); else { box.innerHTML = icon("output"); box.append(el("span", "", name)); }
  return box;
};
export const plain = text => first(text).replace(/^[#>*+\-\s]+/, "").replace(/[*_`]/g, "");      // a line of markdown without its signs

// Make what is on the page like something new, and touch only what differs. So what the user selected and where they are stay, while the model writes more.
function grow(old, now) {
  if (old.nodeName !== now.nodeName || old.dataset?.key !== now.dataset?.key || [old, now].some(n => /^(after|error)$/.test(n.className))) { old.replaceWith(now); return; }
  if (old.nodeType === Node.TEXT_NODE) {
    let same = 0;
    while (same < old.length && old.data[same] === now.data[same]) same++;
    if (same < old.length || same < now.length) old.replaceData(same, old.length - same, now.data.slice(same));
    return;
  }
  if (old.nodeName === "BUTTON") return;
  for (const { name } of [...old.attributes]) if (name !== "open" && !now.hasAttribute(name)) old.removeAttribute(name);        // what the user opened stays open
  for (const { name, value } of now.attributes) if (name !== "open" && old.getAttribute(name) !== value) old.setAttribute(name, value);
  growAll(old, [...now.childNodes]);
}
export function growAll(into, made) {
  const had = [...into.childNodes];
  made.forEach((n, i) => had[i] ? grow(had[i], n) : into.append(n));
  had.slice(made.length).forEach(n => n.remove());
}
