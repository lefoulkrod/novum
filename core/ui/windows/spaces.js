// ---- spaces: the layouts that the user switches between ----

import { save, state } from "./common.js";
import { everywhere, has, homeOf } from "./tree.js";

export const wanted = new Set();                      // views that asked for the user from a space that is not on the page. See input.js
export const wants = space => [...wanted].find(name => state.page.spaces.find(s => has(s, name)) === space);       // only the first space that has it says so
export let left = null;       // the name of the space that the user was in before this one
export function enter(space) {                        // each space is as the user left it
  if (!space || space === state.layout) return;
  left = state.layout.name; state.layout = space;
  const name = wants(space);
  if (name) { const n = homeOf(name); delete n.minimized; n.open = state.current = name; }
  save(true);
}
const free = (name, but) => { let n = 1, now = name; while (state.page.spaces.some(s => s !== but && s.name === now)) now = `${name} ${++n}`; return now; };
export function add(name) {                           // what is in it is up to the user
  const space = { name: free(name), docked: null, windows: [] };
  state.page.spaces.push(space); enter(space);
}
export function pin(space) {                          // in the bar on top, or not. The pinned ones come first, so that the first in the bar has the key 1
  space.pinned = !space.pinned; state.page.spaces.sort((a, b) => !!b.pinned - !!a.pinned); save();
}
export function rename(space, name) {
  space.name = free(name, space); save();
}
export function remove(space) {                       // its views are only closed. Gives what puts it back
  const all = state.page.spaces, i = all.indexOf(space), here = space === state.layout;
  all.splice(i, 1);
  state.page.closed.push(...everywhere(space).flatMap(n => n.tabs).filter(name => !all.some(s => has(s, name))));
  if (here) enter(all[Math.max(0, i - 1)]); else save();
  return () => {
    const back = everywhere(space).flatMap(n => n.tabs);
    state.page.closed = state.page.closed.filter(name => !back.includes(name));
    space.name = free(space.name); state.page.spaces.splice(i, 0, space); if (here) enter(space); else save();
  };
}
