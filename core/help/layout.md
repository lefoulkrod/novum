# /home/agent/layout.json: where the windows are

The user changes this file by dragging, and you by editing it. Read it first, and change only what you need. The page follows at once.

- A view is called `<app>/<view>`, such as Notes/main for /home/agent/apps/Notes/views/main.html.
- `docked` fills the page with rows and columns, such as `{"row": [{"tabs": ["Chat/history"], "size": 1}, {"column": [{"tabs": ["Chat/chat"]}, {"tabs": ["Notes/main", "List/main"]}], "size": 4}]}`. `size` is compared to the parts beside it.
- `windows` float over that, in percent of the page, such as `{"tabs": ["Clock/main"], "left": 60, "top": 10, "width": 30, "height": 40}`. The last one is in front. `"minimized": true` makes one a button in the bar on top.
- `closed` lists views that stay closed. A view that is nowhere in the file opens on the right, so to have it somewhere else, put it in the file before you make it.
- `"fill": "Notes/main"` makes one view the whole page, for an interface of your own. A phone starts with it.
- `"header": "thin"` makes the bar on top a thin strip.
- With a mistake in the file, the page stays as it was and you are told.
