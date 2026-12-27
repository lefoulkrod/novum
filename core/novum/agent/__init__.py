"""The agent: a loop that gives a model a shell until it answers without using it."""
from ._briefing import Briefing
from ._loop import Agent
from ._shell import Shell

__all__ = ["Agent", "Briefing", "Shell"]
