changed: The API of Chat is smaller, and says all about a chat in one answer

- `GET /chats/ID` also has what the model is writing as `draft`, its side chats as `sides`, and its name, model and `unseen` as `about`. Ask with `?after=MARK` for only what is new. `/draft`, `/sides` and `GET /chats/ID/model` are gone.
- `POST /chats/ID/about` takes the place of `/title`, `/seen` and `/model`. `POST /chats/ID/retry` takes the place of `/again`.
- `GET /chats/ID/pictures/NAME` gives a picture by the name of its file in data/files/ID. If you add one to a chat yourself, put it there. `/shows` is gone.
- `GET /providers` is now `{"picked", "providers"}`, where `picked` is the model of new chats. `GET /providers/NAME` takes the place of `/model/NAME`. `/views` is gone: a view asks `await novum.has("Garden/plant")`.
- In chats.js, what `chats.follow` gives has `draft`, `about` and `sides`, and `chats.sides`, `chats.model` and `chats.shown` are gone. `chats.picture` takes a path, and `chats.retry` takes the place of `chats.again`.
- Convert the programs and views of yours that use these. The README.md of Chat has all calls.
- If you have your own version of Chat, take over chat/agent, chat/api, chat/chats, chat/model, chats.js, main.py and views, and put your own changes back in.
