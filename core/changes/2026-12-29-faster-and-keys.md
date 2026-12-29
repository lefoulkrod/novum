added: A view can know if the user sees it, and the tabs and dividers work with the keyboard

`novum.seen(use)` in /novum.js calls use(true) or use(false) now, and each time the user begins or stops seeing the view. A view in a tab behind another one, minimized, or in a page in the background keeps running, as before. If one of yours does something heavy all the time, such as a live chart or a video, pause that while it is not seen. A view without novum.js finds the same in `open` of the message from the page.

What the user may ask about:

- The Tab key goes to the open tab of a window, then to the buttons beside it, then into the view. The arrow keys, Home and End go from tab to tab, and Delete closes one.
- The Tab key also reaches the lines between docked views, and the arrow keys move them.
- Screen readers say which view a tab belongs to, and which views a line is between.
- Dragging a window or a line is faster, most of all with many views open.
