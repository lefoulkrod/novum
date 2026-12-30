import threading


class Turn:
    """A chat that is working."""

    def __init__(self) -> None:
        self.stop = False       # the user pressed stop
        self.hurry = False      # the user sent a message
        self.gone = False       # the user deleted the chat, so nothing more is written in it
        self.writing = threading.Lock()     # held while something is written, so that a chat does not come back after it was deleted
