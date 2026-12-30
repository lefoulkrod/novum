import json
import re
from pathlib import Path

from server.files import write_json


class Looks:
    """The looks that the user can pick from. Each is a file with tokens, <name>.css. The first one is not, because it is what novum.css has."""

    def __init__(self, file: Path, novum_css: Path, first: str, built_in: Path, own: Path | None) -> None:
        """file says which one is picked, and own is the folder with those of the agent. One of them with the name of a built-in one takes its place."""
        self.file, self._novum_css, self._first, self._folders = file, novum_css, first, [f for f in (built_in, own) if f]

    def all(self) -> list[dict[str, str]]:
        """Each with its tokens, so that the page can show how it looks. The first one is on top."""
        rule = re.search(r":root \{.*?\n  \}", self._novum_css.read_text(), re.S)
        found = {self._first: rule[0] if rule else ""}
        for name, file in self._files().items():
            try:
                found[name] = file.read_text()
            except (OSError, ValueError):       # it is not text
                continue
        return [{"id": name, "name": name.replace("-", " ").capitalize(), "css": found[name]} for name in sorted(found, key=lambda name: (name != self._first, name))]

    def picked(self) -> tuple[str, Path | None, str | None]:
        """Its name, its file if it is not the first one, and what is wrong. With a mistake it is the first one."""
        try:
            name = json.loads(self.file.read_text())["look"] if self.file.is_file() else self._first
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as e:
            return self._first, None, f'it must be like {{"look": "{self._first}"}}, and it cannot be read: {e!r}'
        file = self._files().get(name) if isinstance(name, str) else None
        wrong = None if file or name == self._first else f"there is no look {str(name)[:100]!r}. There are {', '.join(sorted({self._first, *self._files()}))}"
        return (self._first if wrong else name), file, wrong

    def pick(self, name: str) -> bool:
        if name != self._first and name not in self._files():
            return False
        write_json(self.file, {"look": name})
        return True

    def _files(self) -> dict[str, Path]:
        return {f.stem: f for folder in self._folders for f in folder.glob("[!.]*.css") if f.is_file()}
