"""What the agent adds to itself: tools and plugins. If one breaks, the agent goes on."""
from ._plugins import Plugins
from ._tools import Tools

__all__ = ["Plugins", "Tools"]
