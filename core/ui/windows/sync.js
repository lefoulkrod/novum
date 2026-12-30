// ---- keeping in step with the layout file ----

import { $, el, post, recovery, stage, state } from "./common.js";
import { drag } from "./drag.js";
import { draw, morph } from "./draw.js";
import { setup } from "./setup.js";
import { arrive, everywhere, fill, full, homeOf, shown, was } from "./tree.js";
import { forget, frames, recall, reload, tell } from "./views.js";

export let views = [];         // what /api/views said last
let version = null;     // of the layout file
export let first = null;       // the layout that novum starts with
let release;            // the version of novum that this page is of
let mark = "", asking = null;   // what the server calls all that this page knows, and the request that waits for something else. See unsure
let saves = 0, saving = Promise.resolve();      // how many saves are not done, and the last of them

function understand(l) {                              // take what makes sense, and the first place of a view that is in it twice
  const list = v => Array.isArray(v) ? v : [], had = new Set();
  const names = v => list(v).filter(t => typeof t === "string" && !had.has(t) && had.add(t));
  const numbers = (n, keys) => { for (const k of keys) if (!Number.isFinite(n[k]) || k === "size" && n[k] <= 0) delete n[k]; return n; };
  const part = n => {
    if (!n || typeof n !== "object") return null;
    if (Array.isArray(n.tabs)) return numbers({ ...n, tabs: names(n.tabs) }, ["size"]);
    const key = ["row", "column"].find(k => Array.isArray(n[k]));
    return key ? numbers({ ...n, [key]: n[key].map(part).filter(Boolean) }, ["size"]) : null;
  };
  return { ...l, docked: part(l.docked), windows: list(l.windows).filter(w => Array.isArray(w?.tabs)).map(w => numbers({ ...w, tabs: names(w.tabs) }, ["left", "top", "width", "height"])), closed: names(l.closed) };
}
let style = "[null,null]", sheets = [];      // which versions of the look and of style.css are on, and their elements
export let currentLook = null;        // its name, and if the user or the agent picked it
export let tokens = "";        // what they set. The views get those too
function restyle(picked, own) {                        // own is style.css, which comes last, so that what the agent sets there wins
  const now = JSON.stringify([picked, own]);
  if (now === style) return;
  style = now;
  const old = sheets;
  sheets = [picked && "/look.css?" + encodeURIComponent(picked), own && "/style.css?" + own].filter(Boolean).map(href => el("link", "", { rel: "stylesheet", href }));
  const done = () => {
    old.forEach(s => s.remove());
    // Only the tokens and the color scheme go to the views. Other rules are for this page.
    const token = (r, p) => p.startsWith("--") || p === "color-scheme" ? `${p}: ${r.style.getPropertyValue(p)};` : "";
    tokens = sheets.flatMap(s => [...s.sheet?.cssRules || []]).filter(r => r.selectorText === ":root").map(r => `:root { ${[...r.style].map(p => token(r, p)).join(" ")} }`).join("\n");
    stage.querySelectorAll("iframe").forEach(f => tell(f));
    drawTab();
    if (state.layout) draw();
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
let told = null;        // what /api/views said last, all of it
let complaint = "", complaintTimer;
function say() {
  if (told) $("#status").textContent = told.problem ? "The layout file has a mistake: " + told.problem : down(told) || complaint || (told.recovery ? "Recovery mode: built-in Chat and tools" : "");
}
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
export function save(smooth) {
  if (smooth) morph(); else draw();
  saves++;
  const mine = JSON.stringify(state.layout);
  // One at a time, because each needs the version that the one before it made.
  saving = saving.then(async () => {
    const r = await post("/api/layout", { layout: JSON.parse(mine), version });
    if (r.ok) version = (await r.json()).version; else unsure();      // the agent changed the file: take that one
  }).catch(unsure).finally(() => { saves--; });
}
function unsure() { version = null; mark = ""; asking?.abort(); }      // read the layout anew, now
document.addEventListener("visibilitychange", () => { if (document.hidden) asking?.abort(); });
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
  catch (e) { if (e.name !== "AbortError") $("#status").textContent = "novum is not answering. Trying again."; return; }
  try {
    if (drag || saves || began !== version) return;
    release ??= now.release;
    if (now.release !== release) return location.reload();      // novum was updated, and this page is of the version before
    currentLook = now.look;
    restyle(now.look.version, now.style ?? null);
    first = now.first;
    mode(now.recovery);
    const before = JSON.stringify([views.map(v => [v.name, v.title, v.problem])]);
    views = now.views;
    let changed = before !== JSON.stringify([views.map(v => [v.name, v.title, v.problem])]);
    if (now.layout && now.version !== version) { state.layout = understand(now.layout); version = now.version; changed = true; }
    if (!state.layout) { state.layout = understand(first); changed = true; }
    if (!now.layout) version = now.version;
    if (!told && now.setup && !now.recovery) forget();
    told = now; say();                                // down() needs the views and the layout
    const fresh = views.filter(v => !v.problem && !homeOf(v.name) && !state.layout.closed.includes(v.name));
    if (fresh.length && now.layout) {
      for (const v of fresh) if (v.built_in) state.layout.closed.push(v.name); else { arrive(v.name); state.front = v.name; }
      save(true);
    } else if (changed) morph();
    setup(now.setup);
    if (!reload()) mark = now.mark;
  } catch (e) { console.error(e); }
}

addEventListener("recovery", unsure);       // novum starts again
function mode(on) {
  recovery.known = true;
  if (recovery.on !== on) { recovery.on = on; recall(); for (const f of frames.values()) { f.next?.remove(); f.remove(); } frames.clear(); state.layout = null; version = null; was.clear(); }
  document.body.classList.toggle("recovering", recovery.on);
}
function down(now) {                                  // an app with an open view that does not run. If it is the chat, the user is the only one who can do something.
                                                      // An install that fails is for the agent to repair, so it is shown only for novum's own apps, because without them nobody can tell it
  const wrong = (v, what) => now.problems.some(p => p.in === `apps/${v.app}/${what}`);
  const open = state.layout && everywhere().flatMap(shown).map(name => views.find(v => v.name === name)).find(v => wrong(v, "start") || v.built_in && wrong(v, "install"));
  return open ? `${open.app} does not run. If you cannot chat, use recovery mode` : "";
}

export let undo = false;       // if there is a reset to undo
let undoTimer;
export async function reset() {
  await saving;
  const r = await post("/api/layout/reset");
  if (!r.ok) throw Error("reset did not work");
  for (const f of frames.values()) { f.next?.remove(); f.remove(); }        // load the chat again too
  frames.clear(); state.front = null; unsure(); state.layout = null; was.clear(); restyle(null, null);
}
function offer(on) {                                  // for ten seconds after a reset, the bar on top has a button that undoes it
  undo = on; $("#undo").hidden = !on;
  clearTimeout(undoTimer);
  if (on) undoTimer = setTimeout(() => offer(false), 10000);
}
export async function resetAll() {
  try { await reset(); offer(true); } catch { complain("Reset did not work. Try again."); }
  refresh();
}
export async function unreset() {
  try { offer(false); await saving; await post("/api/layout/undo"); unsure(); } catch { complain("Undo did not work. Try again."); }
  refresh();
}
recovery.also.push(() => full() && ["back", "Show all windows", () => fill(null)]);       // in the menu of the recovery button
$("#undo").onclick = unreset;
