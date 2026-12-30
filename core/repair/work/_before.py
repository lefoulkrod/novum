import shutil
from pathlib import Path

LARGE = 5_000_000       # bytes of a file that is not kept. It is no program
NOT = ("data", ".venv", "node_modules", ".git", "__pycache__")


class Before:
    """Keeps the files as they were before a repair: the last time for each thing."""

    def __init__(self, home: Path, to: Path) -> None:
        self._home, self._to = home, to

    def keep(self, what: str, anew: bool) -> Path | None:
        """Where they are now. None if there are none, such as for a built-in app. If not anew, those that are kept already stay."""
        name = {"layout": "layout.json", "look": "look.json"}.get(what, what)
        source, to = self._home / name, self._to / name
        if to.exists() and not anew:
            return to
        try:
            shutil.rmtree(to, ignore_errors=True)
            to.parent.mkdir(parents=True, exist_ok=True)
            if source.is_file():
                shutil.copy2(source, to)
            elif source.is_dir():
                shutil.copytree(source, to, symlinks=True, ignore=_not_kept)
        except (OSError, shutil.Error) as e:        # some can be missing then
            print(f"not all of {source} could be kept. {e}", flush=True)
        return to if to.exists() else None


def _not_kept(folder: str, names: list[str]) -> list[str]:
    def skip(file: Path) -> bool:
        return file.name in NOT or (not file.is_symlink() and not file.is_dir() and (not file.is_file() or file.stat().st_size > LARGE))

    return [n for n in names if skip(Path(folder, n))]
