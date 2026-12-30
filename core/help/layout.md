# /home/agent/layout.json: where the windows are

The user changes this file by dragging, and you by editing it. Read it first, and change only what you need. The page follows at once.

- A view is called `<app>/<view>`, such as Notes/main for /home/agent/apps/Notes/views/main.html.
- `spaces` lists named layouts that the user switches between. `"space"` is the name of the one on the page. An app can be in many spaces, and is the same app in each.
- A space is `{"name": "Playtest", "docked": ..., "windows": [...], "fill": ...}`. `"pinned": true` puts its name in the bar on top. Pinned ones come first in the list.
- `docked` fills the page with rows and columns, such as `{"row": [{"tabs": ["Chat/history"], "size": 1}, {"column": [{"tabs": ["Chat/chat"]}, {"tabs": ["Notes/main", "List/main"]}], "size": 4}]}`. `size` is compared to the parts beside it.
- `windows` float over that, in percent of the page, such as `{"tabs": ["Clock/main"], "left": 60, "top": 10, "width": 30, "height": 40}`. The last one is in front. `"minimized": true` makes one a button in the bar on top.
- `closed`, beside `spaces`, lists views that stay closed. A view that is nowhere in the file opens on the right of the space on the page, so to have it somewhere else, put it in the file before you make it.
- `"fill": "Notes/main"` in a space makes one view the whole page, for an interface of your own. A phone starts with it.
- `"header": "thin"`, beside `spaces`, makes the bar on top a thin strip.
- With a mistake in the file, the page stays as it was and you are told.
