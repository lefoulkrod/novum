// ---- keeping in step with the layout file ----

import { $, el, post, redraw, save, state } from "./common.js";
import { drag } from "./drag.js";
import { arrive, has, was } from "./tree.js";
import { frames, reload, restyle } from "./views.js";

let version = null;     // of the layout file
let release;            // the version of novum that this page is of
let mark = "", asking = null;   // what the server calls all that this page knows, and the request that waits for something else. See unsure
let saves = 0, saving = Promise.resolve();      // how many saves are not done, and the last of them

function understand(l) {                              // take what makes sense, and the first place of a view that is in it twice
  const list = v => Array.isArray(v) ? v : [];
  let had = new Set();
  const names = v => list(v).filter(t => typeof t === "string" && !had.has(t) && had.add(t));
  const numbers = (n, keys) => { for (const k of keys) if (!Number.isFinite(n[k]) || k === "size" && n[k] <= 0) delete n[k]; return n; };
  const part = n => {
    if (!n || typeof n !== "object") return null;
    if (Array.isArray(n.tabs)) return numbers({ ...n, tabs: names(n.tabs) }, ["size"]);
    const key = ["row", "column"].find(k => Array.isArray(n[k]));
    return key ? numbers({ ...n, [key]: n[key].map(part).filter(Boolean) }, ["size"]) : null;
  };
  const space = s => { had = new Set(); return { ...s, docked: part(s.docked), windows: list(s.windows).filter(w => Array.isArray(w?.tabs)).map(w => numbers({ ...w, tabs: names(w.tabs) }, ["left", "top", "width", "height"])) }; };
  const spaces = l.spaces.map(space);
  had = new Set();
  return { ...l, spaces, closed: names(l.closed) };
}
function turn(l) { state.page = understand(l); state.layout = state.page.spaces.find(s => s.name === state.page.space) ?? state.page.spaces[0]; }
let style = "[null,null]", sheets = [];      // which versions of the look and of style.css are on, and their elements
export let currentLook = null;        // its name, and if the user or the agent picked it
function dress(picked, own) {                          // own is style.css, which comes last, so that what the agent sets there wins
  const now = JSON.stringify([picked, own]);
  if (now === style) return;
  style = now;
  const old = sheets;
  sheets = [picked && "/look.css?" + encodeURIComponent(picked), own && "/style.css?" + own].filter(Boolean).map(href => el("link", "", { rel: "stylesheet", href }));
  const done = () => {
    old.forEach(s => s.remove());
    // Only the tokens and the color scheme go to the views. Other rules are for this page.
    const token = (r, p) => p.startsWith("--") || p === "color-scheme" ? `${p}: ${r.style.getPropertyValue(p)};` : "";
    restyle(sheets.flatMap(s => [...s.sheet?.cssRules || []]).filter(r => r.selectorText === ":root").map(r => `:root { ${[...r.style].map(p => token(r, p)).join(" ")} }`).join("\n"));
    drawTab();
    if (state.layout) redraw();
  };
  let left = sheets.length;
  if (!left) return done();
  for (const s of sheets) s.onload = s.onerror = () => { if (!--left) done(); };      // the old ones stay until the new ones are there, so that nothing flashes
  document.head.append(...sheets);
}
function drawTab() {                                  // the icon in the browser tab. It cannot read the tokens, so they are written in it
  const logo = $("#i-logo"), color = (part, what) => getComputedStyle(logo.querySelector(part))[what];
  $("link[rel=icon]").href = "data:image/svg+xml," + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96" style="--color-logo-tile: ${color("rect", "fill")}; --color-logo: ${color("path", "stroke")}">${logo.innerHTML}</svg>`);
}
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", drawTab);
let told = false;       // if /api/views said something once
let complaint = "", complaintTimer;
const say = () => { if (told) $("#status").textContent = complaint; };
function complain(text) {                             // says for five seconds what did not work
  complaint = text; say();
  clearTimeout(complaintTimer); complaintTimer = setTimeout(() => { complaint = ""; say(); }, 5000);
}
export async function setScheme(scheme) {              // light, dark, or null for as the screen is. It is in style.css
  const r = await post("/api/scheme", { scheme }).catch(() => null);
  if (!r?.ok) complain("The look could not be changed.");
  refresh();
}
export const ownColors = () => sheets.some(s => s.href.includes("/style.css") && [...s.sheet?.cssRules || []].some(r => r.selectorText === ":root" && [...r.style].some(p => p.startsWith("--color-"))));      // they win over any look
export async function pickLook(name) {
  const r = await post("/api/look", { look: name }).catch(() => null);
  if (!r?.ok) complain("The look could not be changed.");
  await refresh();
}
addEventListener("save", () => {
  saves++;
  state.page.space = state.layout.name;
  const mine = JSON.stringify(state.page);
  // One at a time, because each needs the version that the one before it made.
  saving = saving.then(async () => {
    const r = await post("/api/layout", { layout: JSON.parse(mine), version });
    if (r.ok) version = (await r.json()).version; else unsure();      // the agent changed the file: take that one
  }).catch(unsure).finally(() => { saves--; });
});
const heard = yes => { dispatchEvent(new CustomEvent("answers", { detail: yes })); };      // if novum answers
function unsure() { version = null; mark = ""; asking?.abort(); }      // read the layout anew, now
document.addEventListener("visibilitychange", () => { if (document.hidden) { asking?.abort(); heard(true); } });
export async function follow() {                      // for ever. The server answers when something changed
  while (true) {
    // Nobody sees this page. A browser has only 6 connections to novum for all its tabs, so this one gives its own back
    while (document.hidden && state.layout) await new Promise(done => document.addEventListener("visibilitychange", done, { once: true }));
    const mine = asking = new AbortController();
    await refresh(AbortSignal.any([mine.signal, AbortSignal.timeout(30000)]));      // longer than the server lets it wait
    await new Promise(r => setTimeout(r, 500));
  }
}
export async function refresh(signal) {               // with a signal, it waits until there is something that this page does not know
  const began = version, knew = signal ? mark : "";
  let now;
  mark = "";                                          // until all of the answer is used
  try { now = await (await fetch("/api/views" + (knew && "?after=" + knew), { signal })).json(); }
  catch (e) { if (e.name !== "AbortError") heard(false); return; }
  heard(true);
  try {
    if (drag || saves || began !== version) return;
    release ??= now.release;
    if (now.release !== release) return location.reload();      // novum was updated, and this page is of the version before
    currentLook = now.look;
    dress(now.look.version, now.style ?? null);
    state.first = now.first.spaces[0];
    const before = JSON.stringify([state.views.map(v => [v.name, v.title, v.problem])]);
    state.views = now.views; state.versions = now.versions;
    let changed = before !== JSON.stringify([state.views.map(v => [v.name, v.title, v.problem])]);
    if (now.layout && now.version !== version) { turn(now.layout); version = now.version; changed = true; }
    if (!state.layout) { turn(now.first); changed = true; }
    if (!now.layout) version = now.version;
    if (!told) dispatchEvent(new Event("ready"));       // for index.html
    told = true; say();
    const fresh = state.views.filter(v => !v.problem && !state.page.spaces.some(s => has(s, v.name)) && !state.page.closed.includes(v.name));
    if (fresh.length && now.layout) {
      for (const v of fresh) if (v.built_in) state.page.closed.push(v.name); else { arrive(v.name); state.front = v.name; }
      save(true);
    } else if (changed) redraw(true);
    dispatchEvent(new CustomEvent("news", { detail: now }));       // for repair.js
    if (!reload()) mark = now.mark;
  } catch (e) { console.error(e); }
}

export let undo = null;        // {text, act}: what the last thing that can be undone was
let undoTimer;
export async function reset() {
  await saving;
  const r = await post("/api/layout/reset");
  if (!r.ok) throw Error("reset did not work");
  for (const f of frames.values()) { f.next?.remove(); f.remove(); }        // load the chat again too
  frames.clear(); state.front = null; unsure(); state.layout = null; was.clear(); dress(null, null);
}
export function offer(text, act) {                   // for ten seconds after a reset, or after a space is removed, the bar on top has a button that undoes it
  undo = text ? { text, act: () => { offer(); act(); } } : null; $("#undo").hidden = !undo; $("#undo span").textContent = text ?? "";
  clearTimeout(undoTimer);
  if (undo) undoTimer = setTimeout(offer, 10000);
}
export async function resetAll() {
  try { await reset(); offer("Undo reset", unreset); } catch { complain("Reset did not work. Try again."); }
  refresh();
}
async function unreset() {
  try { await saving; await post("/api/layout/undo"); unsure(); } catch { complain("Undo did not work. Try again."); }
  refresh();
}
// The user can run the built-in apps instead of the agent's own versions of them, such as when those are broken, and go back
export const versions = () => Object.values(state.versions.names).join(" and ");
export async function useBuiltIn(yes) {
  const r = await post("/api/only-built-in", { yes }).catch(() => null);
  if (!r?.ok) complain("That did not work. Try again.");
  await refresh();
  return !!r?.ok;
}
$("#undo").onclick = () => undo?.act();
