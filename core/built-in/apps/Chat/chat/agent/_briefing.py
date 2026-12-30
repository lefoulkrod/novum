from pathlib import Path

from chat.files import read_json
from chat.plugins import Plugins, Tools
from chat.problems import Problems


class Briefing:
    """What the model is told besides the conversation."""

    def __init__(self, prompts: list[Path], tools: Tools, plugins: Plugins, problems: Problems, repairs: Path | None = None) -> None:
        """prompts are the files with the instructions, and repairs the one where novum says what it repairs itself now."""
        self._prompts, self._tools, self._plugins, self._problems, self._repairs = prompts, tools, plugins, problems, repairs

    def core(self, chat: Path) -> str:
        """Only the instructions. chat is the file of the conversation."""
        return "\n\n".join([*(p.read_text().strip() for p in self._prompts), f"This chat is {chat}."])

    def full(self, chat: Path) -> str:
        """With the tools and the plugins."""
        return "\n\n".join(t for t in [self.core(chat), self._tools.describe(without="shell"), *self._plugins.prompts()] if t)

    def now(self) -> list[str]:
        """What is wrong at this moment."""
        repaired = read_json(self._repairs).get("working") if self._repairs else None
        also = [f"Novum is repairing {', '.join(map(str, repaired))} by itself now. Leave that alone, unless the user asks for it."] if isinstance(repaired, list) and repaired else []
        return [f"Problem {p['id']} in {p['in']}: {p['problem']}" for p in self._problems.now()] + also
