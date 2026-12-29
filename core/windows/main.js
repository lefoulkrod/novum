// Where the page starts. index.html loads this file, and each file loads the ones that it names at its top.

import { asked, stage, state } from "./common.js";
import { draw } from "./draw.js";
import { refresh, reset } from "./sync.js";

new ResizeObserver(() => state.layout && draw()).observe(stage);

(async () => {
  await asked;                              // /?recovery, in index.html
  if (location.search === "?reset") {       // for when a view hangs the page, or a style hides the button: nothing is loaded before this
    while (!await reset().then(() => true, () => false)) await new Promise(r => setTimeout(r, 1000));
    history.replaceState(null, "", "/");
  }
  while (true) { await refresh(); await new Promise(r => setTimeout(r, 500)); }
})();
