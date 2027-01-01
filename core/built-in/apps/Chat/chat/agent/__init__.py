"""The agent: a loop that gives a model a shell, and eyes, until it answers without using them."""
from ._briefing import Briefing
from ._eyes import Eyes
from ._loop import Agent
from ._shell import Shell

__all__ = ["Agent", "Briefing", "Eyes", "Shell"]
