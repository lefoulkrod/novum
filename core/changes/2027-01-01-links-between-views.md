changed: Views open each other with a link, such as `novum.show("Garden/plant#quince")`, and `novum.notify` tells the ones that are open something. `novum.share` and `novum.shared` are gone

- What is after the # is in `location.hash` of the view that opens, as on any website. It is kept when the view or the page loads again. The links to views in your answers can have it too.
- `novum.notify("Garden/watered", "quince")` reaches the other views that are open in the same browser tab and called `novum.listen("Garden/watered", use)`. Nothing keeps it.
- In each view that uses `novum.share` or `novum.shared`, use a link when it opens something in another view, `novum.notify` when it only tells that something happened, and a file in `data` for what must stay.
- The open chat is in the link of Chat: `novum.show("Chat/chat#<id>")`. `Chat/open` and `Chat/place` are gone. Listen to `Chat/opened` to hear which one is open, and notify `Chat/which` to ask.
- If you have your own version of Chat, take over chats.js, views/chat/chat.js and views/history.html, and put your own changes back in. In one of Providers, call `novum.notify` in place of `novum.share` at the end of views/main/main.js.
