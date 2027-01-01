// What all files here use. A file uses only those further down in this list, and none uses one that uses it back:
//   main             where the page starts
//   input, draw      what the user and the views do, and what is on the page
//   command-center, menus, repair, looks
//   sync             the layout, the look and what is new, from and to novum
//   drag, place      moving things, and where they are on the page
//   views, spaces    the iframes, and the layouts that the user switches between
//   tree             the layout that is on the page
//   common
// The other way, a file says what happened with an event of the window, and whoever has to do something listens: "redraw" and "save" below, and "news" and "answers" in sync.js.

export const $ = s => document.querySelector(s), menu = $("#menu"), stage = $("#stage");
export const el = (tag, cls, props) => Object.assign(document.createElement(tag), { className: cls || "" }, props);
export const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;      // the drawings are at the top of index.html
export const post = (path, body) => fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
export const mac = /Mac|iP(hone|ad)/.test(navigator.platform);
// Where the Secrets window is, with the look that this page has now. more is what to open it for, as in novum.secrets()
export const secretsAt = (more = {}) => `${location.protocol}//${location.hostname}:${+location.port + 11}/#${getComputedStyle(document.documentElement).colorScheme}&${new URLSearchParams(more)}`;
export const state = {
  page: null,           // the whole layout file, with every space. See tree.js
  layout: null,         // the space that is on the page: a tree
  first: null,          // the space that novum starts with
  views: [],            // what /api/views said last
  versions: { names: {}, off: false },      // the built-in apps that the agent has its own version of, and if the built-in ones run anyway
  front: null,          // the view that a phone shows
  current: null,        // the view that the user is in. The keys are for this one
  found: null,          // the view that the command center went to, for a moment
  small: false,         // if this is a phone
  gap: 8,               // --gap in the style
};
export const redraw = smooth => { dispatchEvent(new CustomEvent("redraw", { detail: smooth })); };      // smooth: what moved slides to its new place
export const save = smooth => { redraw(smooth); dispatchEvent(new Event("save")); };      // after each change of the layout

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
