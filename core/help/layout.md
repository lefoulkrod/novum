# /home/agent/layout.json: where the windows are

The user changes this file by dragging, and you by editing it. The page follows it at once. Read it before you change it.

```bash
cat > /home/agent/layout.json <<'EOF_LAYOUT'
{
  "docked": {"row": [
    {"tabs": ["Chat/history"], "size": 1},
    {"column": [{"tabs": ["Chat/chat"], "size": 3}, {"tabs": ["Notes/main", "List/main"], "open": "List/main"}], "size": 4}
  ]},
  "windows": [{"tabs": ["Clock/main"], "left": 60, "top": 10, "width": 30, "height": 40}],
  "closed": ["Old/main"]
}
EOF_LAYOUT
```

- docked fills the page. Rows and columns can hold each other. size is compared to the parts beside it, and is 1 if left out.
- A view is called `<app>/<view>`, such as Notes/main for /home/agent/apps/Notes/views/main.html.
- windows float over the rest, in percent of the page. The last one is in front. One with "minimized": true is only a button in the bar on top, and in the command center.
- closed views stay closed. A view that is nowhere in the file opens on the right. If you want it somewhere else, put it in the file before you make the view.
- "fill": "Notes/main" makes one view the whole page under the bar on top, with the tabs that are beside it. The user does this too, and goes back, with the last button on its row of tabs. A phone always shows one view, and starts with this one. To build an interface of your own, use it with a thin bar. Remove it to get the windows back.
- "header": "thin" makes the bar on top a thin strip with only an arrow, and "whole" or nothing gives all of it. The user does this with the arrow in the bar. It never opens by itself. What the user must know, such as that Chat does not run, is in the whole bar only, so they do not see it while the bar is thin.
- If the file has a mistake, the page stays as it was, and you are told what is wrong.
- The user can reset the page from its command center. That brings back the first layout and look, and moves your files to layout.old.json and style.old.css.
