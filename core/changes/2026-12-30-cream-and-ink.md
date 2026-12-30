changed: novum looks like blue ink on cream paper

The page took its colors from the icon. The windows are cream, the page behind them is a darker cream, and buttons and links are dark blue instead of teal. In the dark it is a warm brown with cream text. The n in the icon is blue too, no longer red.

- The tokens have the same names, so a view that uses them has the new look at once. A view with colors of its own can look out of place now. Use the tokens in it.
- What /home/agent/style.css sets still wins. If it sets only some of the colors, look at the page, light and dark, to see if they still fit.
- Red is only for errors, with `--color-danger`.
- A version of your own of Chat keeps its old icon. To change it, copy the line with `id="i-logo"` from /core/built-in/apps/Chat/views/chat.html into yours.
