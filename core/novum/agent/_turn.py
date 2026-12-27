import subprocess


class Turn:
    """A chat that is working."""

    def __init__(self) -> None:
        self.stop = False       # the user pressed stop
        self.hurry = False      # the user sent a message
        self.proc: subprocess.Popen[bytes] | None = None        # the command it waits for
