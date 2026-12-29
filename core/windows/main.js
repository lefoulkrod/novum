// Where the page starts. index.html loads this file, and each file loads the ones that it names at its top.

import { $, asked, placeRescue, stage, state } from "./common.js";
import { draw } from "./draw.js";
import { follow, reset } from "./sync.js";
import { collapse, fill, thin } from "./tree.js";

new ResizeObserver(() => state.layout && draw()).observe(stage);
// The thin bar has only the arrow, and the recovery button comes back with the rest of the bar. While there is something to tell the user, or if a style hides
// the arrow, there is no arrow to open the bar with. Then the recovery button is there whatever the layout says, in the corner.
// It is there too if the bar is not really thin, because its style did not load
const bar = $("header"), arrow = $("#collapse"), sized = new ResizeObserver(() => placeRescue(!arrow.offsetWidth ? 15 : thin() && bar.offsetHeight < 40 ? null : 43));
sized.observe(bar); sized.observe(arrow);
$("#windows").onclick = () => fill(null);
bar.onclick = e => { if (e.target.closest("#collapse") || thin() && !e.target.closest("button")) collapse(); };      // the strip opens wherever it is clicked

(async () => {
  await asked;                              // /?recovery, in index.html
  if (location.search === "?reset") {       // for when a view hangs the page, or a style hides the button: nothing is loaded before this
    while (!await reset().then(() => true, () => false)) await new Promise(r => setTimeout(r, 1000));
    history.replaceState(null, "", "/");
  }
  follow();
})();
