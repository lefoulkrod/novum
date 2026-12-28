"""The model that answers, reached through a model tool: a program that talks to one service."""
from ._model import Model, RefusedError

__all__ = ["Model", "RefusedError"]
