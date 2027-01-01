added: Beside the name of its model, Chat shows if that sees pictures, and how much it reads at once

- It comes from `--about` of the provider. What a provider does not know is left out, so a provider of your own shows more when it prints `limit` and `sees`.
- In the API of Chat, `/model/<provider>?about=<model>` gives that, with the efforts, in place of `?efforts=<model>`. In chats.js, `chats.about` takes the place of `chats.efforts`.
- If you have your own version of Chat, take over chat/api, chat/model, chats.js and views, and put your own changes back in.
