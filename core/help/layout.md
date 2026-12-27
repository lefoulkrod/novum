# /root/layout.json: where the windows are

The user changes this file by dragging, and you by editing it. The page follows it at once. Read it before you change it.

```bash
cat > /root/layout.json <<'EOF_LAYOUT'
{
  "docked": {"row": [
    {"tabs": ["History"], "size": 1},
    {"column": [{"tabs": ["Chat"], "size": 3}, {"tabs": ["Notes", "List"], "open": "List"}], "size": 4}
  ]},
  "windows": [{"tabs": ["Clock"], "left": 60, "top": 10, "width": 30, "height": 40}],
  "closed": ["Old"]
}
EOF_LAYOUT
```

- docked fills the page. Rows and columns can hold each other. size is compared to the parts beside it, and is 1 if left out.
- windows float over the rest, in percent of the page. The last one is in front. One with "minimized": true is only a button in the bar on top.
- closed views stay closed. A view that is nowhere in the file opens on the right.
- The page skips what it does not understand.
- The user can reset the page from its search box. That brings back the first layout and look, and moves your files to layout.old.json and style.old.css.
