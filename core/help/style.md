# /root/style.css: how the page looks

This is added to the page around the views: its tabs, borders, colors and spacing. It works as soon as you save it. /core/index.html has the names to use. Views have their own styles, so change those in the view.

```bash
cat > /root/style.css <<'EOF_STYLE'
:root { --gap: 10px; --accent: #d08000; --line: #7a6a50; --soft: #f3ead8; --bg: #fffaf0; }
body { background: #e4d8c0; }
.group { border-radius: 0; }
EOF_STYLE
```

If you delete the file, the first look is back. So it is when the user presses Reset.
