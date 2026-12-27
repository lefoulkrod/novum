from pathlib import Path

from novum.extensions import Plugins, Startup, Tools
from novum.views import Layout, Views


class Briefing:
    """What the model is told besides the conversation."""

    def __init__(self, prompt: Path, tools: Tools, plugins: Plugins, startup: Startup, views: Views, layout: Layout) -> None:
        """prompt is the file with the core's own instructions."""
        self._prompt, self._tools, self._plugins, self._startup, self._views, self._layout = prompt, tools, plugins, startup, views, layout
        self.last_step: str | None = None       # what was wrong with it

    def core(self, chat: Path) -> str:
        """Only the core's instructions. chat is the file of the conversation."""
        return f"{self._prompt.read_text().strip()}\n\nThis chat is {chat}."

    def full(self, chat: Path) -> str:
        """With what the agent added."""
        return "\n\n".join(t for t in [self.core(chat), self._tools.describe(), *self._plugins.prompts()] if t)

    def problems(self) -> dict[str, str]:
        last = {"the last step": self.last_step} if self.last_step else {}
        return {**self._plugins.problems, **self._startup.problems, **last}

    def now(self) -> list[str]:
        """What is wrong or new at this moment."""
        said = [f"Problem in {k}: {v}" for k, v in self.problems().items()]
        said += [f"Problem in views/{v['name']}: {v['problem']}" for v in self._views.list() if v["problem"]]
        if wrong := self._layout.read()[2]:
            said.append(f"Problem in {self._layout.file}: {wrong}")
        return said + self._layout.take_news()
