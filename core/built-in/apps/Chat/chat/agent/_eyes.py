from pathlib import Path
from typing import Any

KINDS = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF8")      # a model refuses the whole chat if a file is not a picture


class Eyes:
    """The tool that shows the model a picture. The shell is how it does things, and this is how it sees them."""

    def __init__(self, home: Path) -> None:
        """home is where a path begins that does not say where."""
        self._home = home

    def definition(self) -> dict[str, Any]:
        return {
            "name": "look",
            "description": "See a picture, such as a screenshot of something you made. The file must be there already, so make it in an earlier step.",
            "parameters": {"type": "object", "required": ["path"], "properties": {
                "path": {"type": "string", "description": f"A PNG, JPEG, WebP or GIF, such as {self._home}/page.png"}}},
        }

    def run(self, path: str) -> dict[str, Any]:
        """Gives what the model is told, with the picture."""
        file = self._home / path.removeprefix("~/")
        why = _mistake(file)
        return {"role": "tool", "tool_name": "look", **({"content": f"[not shown: {file} {why}]"} if why else {"content": str(file), "attached": [{"picture": str(file)}]})}


def _mistake(file: Path) -> str:
    """Why the model cannot be shown this. Empty if it can."""
    try:
        if not file.is_file():
            return "is not a file"
        with file.open("rb") as f:
            start = f.read(12)
        return "" if start.startswith(KINDS) or (start[:4], start[8:]) == (b"RIFF", b"WEBP") else "is not a PNG, JPEG, WebP or GIF. Convert it first"
    except (OSError, ValueError) as e:
        return f"cannot be read. {e}"
