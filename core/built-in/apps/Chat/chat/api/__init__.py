"""What the views, other apps and the agent's programs can ask of Chat. Novum passes on what is sent to /apps/Chat/api."""
from ._server import api_server

__all__ = ["api_server"]
