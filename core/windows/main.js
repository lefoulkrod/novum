// Where the page starts. index.html loads this file, and each file loads the ones that it names at its top.

import { $, asked, placeRescue, stage, state } from "./common.js";
import { draw } from "./draw.js";
import { refresh, reset } from "./sync.js";
import { collapse, fill, thin } from "./tree.js";

new ResizeObserver(() => state.layout && draw()).observe(stage);
// The bar on top is thin only while it has nothing to say, so this looks at how high it is
const bar = $("header");
new ResizeObserver(() => bar.offsetHeight && bar.offsetHeight < 40 ? placeRescue(0, 16, 24) : placeRescue(8, 12, 32)).observe(bar);
$("#windows").onclick = () => fill(null);
bar.onclick = e => { if (e.target.closest("#collapse") || thin() && !e.target.closest("button")) collapse(); };      // the strip opens wherever it is clicked

(async () => {
  await asked;                              // /?recovery, in index.html
  if (location.search === "?reset") {       // for when a view hangs the page, or a style hides the button: nothing is loaded before this
    while (!await reset().then(() => true, () => false)) await new Promise(r => setTimeout(r, 1000));
    history.replaceState(null, "", "/");
  }
  while (true) { await refresh(); await new Promise(r => setTimeout(r, 500)); }
})();
