// ---- where what is drawn is on the page. draw.js makes it, and drag.js moves it ----

import { redraw } from "./common.js";
import { arrange, size } from "./tree.js";

export const drawn = { groups: [], bars: [] };      // the windows and docked parts, and the lines between docked parts

export function put(e, r, z) {
  Object.assign(e.style, { left: r.x + "px", top: r.y + "px", width: Math.max(0, r.w) + "px", height: Math.max(0, r.h) + "px", zIndex: z });
  return e;
}
export function edgeAt({ x, y, w, h }, side) {               // over the view, and a little outside the window
  const OUT = 5, t = side.includes(" ") ? 16 : 8;     // a corner is thicker
  return { x: side.includes("right") ? x + w + OUT - t : x - OUT, y: side.includes("bottom") ? y + h + OUT - t : y - OUT,
    w: side === "top" || side === "bottom" ? w + 2 * OUT : t, h: side === "left" || side === "right" ? h + 2 * OUT : t };
}
export function placeBar(b) { put(b.el, b, 2); b.el.ariaValueNow = Math.round(100 * size(b.a) / (size(b.a) + size(b.b))); }
export function placeView(g) {                               // under the tabs of its group, inside the border
  const r = { x: g.x + g.line.left, y: g.y + g.strip, w: g.w - g.line.both, h: g.h - g.strip - g.line.top };
  for (const f of [g.frame, g.frame.next]) if (f) put(f, r, g.z + 1);
  return r;
}
export function move() {                              // puts what is drawn at its new place, while something is dragged. What stays where it is is not touched
  const now = arrange(), other = (a, b) => ["x", "y", "w", "h"].some(k => Math.abs(a[k] - b[k]) > .01);
  if (now.groups.length !== drawn.groups.length || now.bars.length !== drawn.bars.length) return redraw();
  now.groups.forEach(({ x, y, w, h }, i) => {
    const g = drawn.groups[i];
    if (!other(g, { x, y, w, h })) return;
    Object.assign(g, { x, y, w, h });
    put(g.el, g, g.z); placeView(g);
    g.edges?.forEach(e => put(e, edgeAt(g, e.side), g.z + 2));
  });
  now.bars.forEach((b, i) => { if (other(drawn.bars[i], b)) placeBar(Object.assign(drawn.bars[i], b)); });
}
