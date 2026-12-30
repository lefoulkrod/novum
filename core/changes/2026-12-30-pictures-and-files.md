added: The user can send you pictures and files in Chat

- They are in data/files/<id of the chat>, and you are told the paths with the message. You see a picture at once if your model can. If it is large, you see a smaller copy, and the path is that of the original.
- They are deleted with the chat. So copy what you use in an app or want to keep.
- In a chat's file, `files` in a message of the user has all paths, and `images` has the pictures you are shown.
- In your own views, `novum.api("<path>", file)` sends a File or a Blob to the API of an app as it is.
