import json
from pathlib import Path

from chat.chats import Chats
from chat.model import Model
from chat.plugins import Plugins, Tools


class Briefing:
    """What the model is told besides the conversation."""

    def __init__(self, prompt: Path, problems: Path, tools: Tools, plugins: Plugins, chats: Chats, model: Model) -> None:
        """prompt is the file with the shipped instructions, and problems is the one in which novum writes what is wrong."""
        self._prompt, self._problems, self._tools, self._plugins, self._chats, self._model = prompt, problems, tools, plugins, chats, model
        self.last_step: str | None = None       # what was wrong with it

    def core(self, chat: Path) -> str:
        """Only the shipped instructions. chat is the file of the conversation."""
        return f"{self._prompt.read_text().strip()}\n\nThis chat is {chat}."

    def full(self, chat: Path) -> str:
        """With what the agent added."""
        return "\n\n".join(t for t in [self.core(chat), self._tools.describe(), *self._plugins.prompts()] if t)

    def problems(self) -> dict[str, str]:
        """What is wrong at this moment."""
        try:
            novum = {str(k): str(v) for k, v in json.loads(self._problems.read_text()).items()}
        except (OSError, ValueError, AttributeError) as e:
            novum = {str(self._problems): f"it cannot be read: {e}"}
        last = {"the last step": self.last_step, "tools/ollama": self._model.problem}
        return {**novum, **self._plugins.problems, **self._chats.problems, **{k: v for k, v in last.items() if v}}

    def now(self) -> list[str]:
        return [f"Problem in {k}: {v}" for k, v in self.problems().items()]
