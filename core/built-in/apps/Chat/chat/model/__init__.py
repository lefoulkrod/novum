"""The model that answers, reached through a provider: a program that talks to one service."""
from ._model import Model, NoAnswerError, RefusedError, StoppedError

__all__ = ["Model", "NoAnswerError", "RefusedError", "StoppedError"]
