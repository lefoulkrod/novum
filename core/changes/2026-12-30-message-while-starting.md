fixed: a message from the user no longer ends a command that is only just starting

On a busy computer the shell could take more than a second to start. A message in that time ended it, and you got "the shell stopped with exit code -10".
