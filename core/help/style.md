# /home/agent/style.css: how everything looks

The look is a list of tokens: named colors, sizes, corners, shadows and fonts. /core/ui/novum.css has the whole list, with a note on each. The page and Chat use only those. To restyle, set tokens in a `:root` rule in this file. It works as soon as you save it, in the page and in every view that uses novum.js.

```bash
cat > /home/agent/style.css <<'EOF_STYLE'
:root {
  --color-accent: light-dark(#b45309, #fdba74);
  --color-on-accent: light-dark(#ffffff, #431407);
  --color-page: light-dark(#efe6d8, #1c1917);
  --radius-lg: 4px;
  --shadow-sm: none;
  --font-sans: Georgia, serif;
  --gap: 10px;
}
EOF_STYLE
```

- Write the selector as `:root` and nothing else. Only the tokens in such a rule reach the views.
- light-dark(a, b) is a on a light screen and b on a dark one. Put `color-scheme: dark` in the rule to make everything dark on every screen. The user can do that from the command center, which changes only that line of this file.
- When you change --color-accent, set --color-on-accent too. It is the text on the accent, and it must be easy to read there. The same goes for --color-text on --color-surface.
- The icon of novum has tokens too: --color-logo is the n, and --color-logo-tile what it is on. They are in the bar on top, in Chat and in the browser tab. If the user asks for other colors, look if the icon still fits.
- Use tokens for everything they cover. Any other rule in this file reaches only the page around the views, and it can break when the page changes. If you need one, /core/ui/windows/windows.css has the names, such as .group, .strip and .tab.
- In a view of your own, link /novum.css and use the tokens, such as `color: var(--color-muted)` and `padding: var(--space-3)`. Then the view follows the look, and any restyle. `<button class="primary">` is the main action. `<button class="quiet">` has no border.
- A style in the view itself wins over the tokens' defaults, so a view can still look different on purpose.

If you delete the file, the first look is back. So it is when the user picks Reset in the command center on top. If a style hides that, the user can open http://localhost:4100/?reset.
