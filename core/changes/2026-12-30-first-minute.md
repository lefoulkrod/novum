fixed: What went wrong in the first minute of a new novum

- After setup, Chat has the model that was picked at once, and an empty box. Before, the browser could still show there what was typed in another novum at the same address.
- When a part of the page or a view does not load, because the network changed for a moment, it loads again by itself. The browser does that each time that a container starts. /novum.js does it for a view, so you need nothing for it, and you are only told when a file is really not there.
- The recovery button works as soon as it is there.
- Your own version of an app such as Chat is on the page at once. It could take ten seconds.
- `ollama --list` leaves out models that cannot chat, such as those for embeddings.
