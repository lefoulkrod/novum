// Where the page starts. index.html loads this file, and each file loads the ones that it names at its top.

import { $, stage, state } from "./common.js";
import { draw } from "./draw.js";
import { follow, reset } from "./sync.js";
import { collapse, thin } from "./tree.js";
import "./input.js";
import "./repair.js";

new ResizeObserver(() => state.layout && draw()).observe(stage);
$("header").onclick = e => { if (e.target.closest("#collapse") || thin() && !e.target.closest("button")) collapse(); };      // the strip opens wherever it is clicked

(async () => {
  if (location.search === "?reset") {       // for when a view hangs the page, or a style hides the button: nothing is loaded before this
    while (!await reset().then(() => true, () => false)) await new Promise(r => setTimeout(r, 1000));
    history.replaceState(null, "", "/");
  }
  follow();
})();
