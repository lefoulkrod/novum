"""What the agent adds to itself: tools, plugins and startup programs. If one breaks, the core goes on."""
from ._plugins import Plugins
from ._startup import Startup
from ._tools import Tools

__all__ = ["Plugins", "Startup", "Tools"]
