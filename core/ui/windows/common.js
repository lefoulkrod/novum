// What all files here use. This one uses none of them, so it is always the first to run.

export const $ = s => document.querySelector(s), menu = $("#menu"), stage = $("#stage");
export const el = (tag, cls, props) => Object.assign(document.createElement(tag), { className: cls || "" }, props);
export const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;      // the drawings are at the top of index.html
export const post = (path, body) => fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
export const mac = /Mac|iP(hone|ad)/.test(navigator.platform);
// Where the Secrets window is, with the look that this page has now. more is what to open it for. See setup.js
export const secretsAt = (more = {}) => `${location.protocol}//${location.hostname}:${+location.port + 11}/#${getComputedStyle(document.documentElement).colorScheme}&${new URLSearchParams(more)}`;
// What more than one file changes. Everything else is changed only by the file that declares it, and the others can only read it.
export const state = {
  page: null,           // the whole layout file, with every space. See tree.js
  layout: null,         // the space that is on the page: a tree
  front: null,          // the view that a phone shows
  current: null,        // the view that the user is in. The keys are for this one
};

let opener = null;      // the button that the open menu belongs to
export function popup(x, y, items, from) {                   // a menu at a place on the page. An item is [icon, text, what it does, more, its key], or null for a line
  menu.replaceChildren(...items.filter(i => i !== false).map(i => {
    if (!i) return el("hr");
    const [name, text, act, more, keys] = i, b = el("button", "", { innerHTML: icon(name), role: "menuitem", onclick: () => { closeMenu(); act?.(); }, ...more });
    b.append(text);
    if (keys) b.append(el("kbd", "", { textContent: (mac ? "⌃⌥" : "Alt+Shift+") + keys }));
    return b;
  }));
  opener?.setAttribute("aria-expanded", false);
  opener = from || null; opener?.setAttribute("aria-expanded", true);
  menu.hidden = false;
  menu.style.left = Math.max(8, Math.min(x, innerWidth - menu.offsetWidth - 8)) + "px";
  menu.style.top = Math.max(8, Math.min(y, innerHeight - menu.offsetHeight - 8)) + "px";
  menu.querySelector("button:enabled")?.focus();
}
export function closeMenu() {
  if (menu.hidden) return;
  const inside = menu.contains(document.activeElement);
  menu.hidden = true; opener?.setAttribute("aria-expanded", false);
  if (inside) opener?.focus();
  opener = null;
}
menu.onkeydown = e => {                               // the arrow keys go from item to item
  const step = { ArrowDown: 1, ArrowUp: -1 }[e.key], all = [...menu.querySelectorAll("button:enabled")];
  if (!step) return;
  e.preventDefault();
  all.at((all.indexOf(document.activeElement) + step) % all.length).focus();
};
addEventListener("pointerdown", e => { if (!e.target.closest("#menu")) closeMenu(); });
