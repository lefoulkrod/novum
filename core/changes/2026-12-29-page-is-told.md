changed: The page shows what you change at once, and novum does not look at all files all the time any more

Linux tells novum when a file changes, and novum tells the page. A new view, layout.json or style.css shows in about a tenth of a second. A view that is open and changes still loads again half a second later, when you are done writing.

- A change that Linux does not tell of can take ten seconds. That is so when a file in the folder of an app is a link, and what it leads to changes. A link to a whole app is fine.
- A page that nobody sees, such as a tab in the background, follows when the user looks at it again.
- `GET /api/views` answers at once, as before. With `?after=<mark>` from the last answer, it waits up to 20 seconds for a change.
