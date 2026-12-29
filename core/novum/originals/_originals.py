import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

from novum.files import hand_over, make_folder, write_json

DATA = "data"       # what an app saves in its folder. It is never a part of the original
NEWER = ("novum has a new version of it. The agent's own has changes, so it was left alone. Compare it with {original}. Take over what is useful and "
         "run `original keep {name}`, or run `original restore {name}` to get the new one.")

type Files = dict[str, str]      # path inside an app -> what is in it, as a hash. A tool is one file, with "" as its path


class Originals:
    """What ships besides the core: apps/<name> and tools/<name>. The agent runs and edits a copy in its home. A file there says what novum
    copied, so that a new version can take the place of a copy that the agent did not change."""

    def __init__(self, folder: Path, home: Path, record: Path, replaced: Path) -> None:
        """folder has the originals. replaced is where a copy goes when its original is put back."""
        self._folder, self._home, self._record, self._replaced = folder, home, record, replaced
        self._now = {f"{kind}/{p.name}": _files(p) for kind in ("apps", "tools") for p in sorted((folder / kind).glob("[!.]*"))}

    def update(self) -> dict[str, str]:
        """Copy what is new to the agent's home. Gives what went wrong, by name."""
        wrong = {}
        for name, new in self._now.items():
            try:
                self._update(name, new)
            except OSError as e:
                wrong[name] = f"it could not be copied to the agent's home. {e}"
        return wrong

    def _update(self, name: str, new: Files) -> None:
        old, own = self._copied().get(name), self._home / name
        if not os.path.lexists(own):
            if old is not None:         # the agent deleted it
                return self._note(name)
            making = own.with_name(f".{own.name}.new")      # so that a half copy never counts as the agent's own
            _delete(making)
            self._copy(name, making)
            making.rename(own)
        elif old != new:
            have = _files(own)
            if any(have.get(f) not in ((old or {}).get(f), new.get(f)) for f in {*(old or {}), *new}):
                return
            for file in {*(old or {})} - {*new}:
                (own / file).unlink(missing_ok=True)
            self._copy(name, own)
        self._note(name)

    def problems(self) -> dict[str, str | None]:
        """What has a new version that the agent must look at. None if it has not."""
        copied = self._copied()
        return {name: NEWER.format(name=name, original=self._folder / name) if copied.get(name) != new and os.path.lexists(self._home / name) else None
                for name, new in self._now.items()}

    def states(self) -> dict[str, str]:
        """How each copy compares to its original."""
        newer, found = self.problems(), {}
        for name, new in self._now.items():
            own = self._home / name
            have = _files(own) if os.path.lexists(own) else None
            same = have is not None and all(have.get(f) == h for f, h in new.items())
            found[name] = "deleted" if have is None else "changed, and there is a new version" if newer[name] else "the original" if same else "changed"
        return found

    def restore(self, name: str) -> Path | None:
        """Put the original back. What an app saved stays where it is. Gives where the copy is now, if there was one."""
        own, aside = self._home / name, self._replaced / f"{Path(name).name}.{int(time.time())}"
        there = os.path.lexists(own)
        if there:
            make_folder(aside.parent)
            if own.is_dir() and not own.is_symlink():       # one by one, so that an app that saves something meanwhile still can
                make_folder(aside)
                for part in own.iterdir():
                    if part.name != DATA:
                        shutil.move(part, aside / part.name)
            else:
                shutil.move(own, aside)
        self._copy(name, own)
        self._note(name)
        return aside if there else None

    def keep(self, name: str) -> None:
        """The agent has seen the new version, and goes on with its own."""
        self._note(name)

    def _copy(self, name: str, to: Path) -> None:
        for file in self._now[name]:
            target = to / file
            make_folder(target.parent)
            making = target.with_name(f".{target.name}.new")
            shutil.copyfile(self._folder / name / file, making)
            shutil.copymode(self._folder / name / file, making)
            hand_over(making)
            making.replace(target)

    def _copied(self) -> dict[str, Any]:
        try:
            value = json.loads(self._record.read_text())
        except (OSError, ValueError, RecursionError):
            return {}
        return {k: v for k, v in value.items() if isinstance(v, dict)} if isinstance(value, dict) else {}

    def _note(self, name: str) -> None:
        copied = self._copied()
        if copied.get(name) != self._now[name]:
            write_json(self._record, {**copied, name: self._now[name]})


def _files(at: Path) -> Files:
    if not at.is_dir():
        return {"": _hash(at)}
    found = {}
    for folder, folders, files in os.walk(at):
        folders[:] = [f for f in folders if f != "__pycache__" and not (f == DATA and Path(folder) == at)]
        for f in files:
            file = Path(folder, f)
            found[str(file.relative_to(at))] = _hash(file)
    return found


def _hash(file: Path) -> str:
    """Of what is in it, and if it can be run."""
    try:
        if not file.is_file():      # to read a pipe never ends
            return "it is not a file"
        return hashlib.sha256(file.read_bytes()).hexdigest() + (" can run" if os.access(file, os.X_OK) else "")
    except OSError:
        return "it cannot be read"


def _delete(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)
