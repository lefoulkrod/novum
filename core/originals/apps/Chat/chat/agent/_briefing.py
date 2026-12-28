import json
from pathlib import Path

from chat.chats import Chats
from chat.model import Model
from chat.plugins import Plugins, Tools


class Briefing:
    """What the model is told besides the conversation."""

    def __init__(self, prompts: list[Path], problems: Path, tools: Tools, plugins: Plugins, chats: Chats, model: Model) -> None:
        """prompts are the files with the instructions, and problems is the one in which novum writes what is wrong."""
        self._prompts, self._problems, self._tools, self._plugins, self._chats, self._model = prompts, problems, tools, plugins, chats, model
        self.last_step: str | None = None       # what was wrong with it

    def core(self, chat: Path) -> str:
        """Only the instructions. chat is the file of the conversation."""
        return "\n\n".join([*(p.read_text().strip() for p in self._prompts), f"This chat is {chat}."])

    def full(self, chat: Path) -> str:
        """With the tools and the plugins."""
        return "\n\n".join(t for t in [self.core(chat), self._tools.describe(), *self._plugins.prompts()] if t)

    def problems(self) -> dict[str, str]:
        """What is wrong at this moment."""
        try:
            novum = {str(k): str(v) for k, v in json.loads(self._problems.read_text()).items()}
        except (OSError, ValueError, AttributeError) as e:
            novum = {str(self._problems): f"it cannot be read: {e}"}
        last = {"the last step": self.last_step} if self.last_step else {}
        return {**novum, **self._plugins.problems, **self._chats.problems, **self._model.problems, **last}

    def now(self) -> list[str]:
        return [f"Problem in {k}: {v}" for k, v in self.problems().items()]
