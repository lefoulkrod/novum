"""The model that answers, reached through a provider: a program that talks to one service."""
from ._model import Model, NotConnectedError, ProviderError, RefusedError, StoppedError

__all__ = ["Model", "NotConnectedError", "ProviderError", "RefusedError", "StoppedError"]
