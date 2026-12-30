from pathlib import Path

from chat.plugins import Plugins, Tools
from chat.problems import Problems


class Briefing:
    """What the model is told besides the conversation."""

    def __init__(self, prompts: list[Path], tools: Tools, plugins: Plugins, problems: Problems) -> None:
        """prompts are the files with the instructions."""
        self._prompts, self._tools, self._plugins, self._problems = prompts, tools, plugins, problems

    def core(self, chat: Path) -> str:
        """Only the instructions. chat is the file of the conversation."""
        return "\n\n".join([*(p.read_text().strip() for p in self._prompts), f"This chat is {chat}."])

    def full(self, chat: Path) -> str:
        """With the tools and the plugins."""
        return "\n\n".join(t for t in [self.core(chat), self._tools.describe(without="shell"), *self._plugins.prompts()] if t)

    def now(self) -> list[str]:
        """What is wrong at this moment."""
        return [f"Problem {p['id']} in {p['in']}: {p['problem']}" for p in self._problems.now()]
