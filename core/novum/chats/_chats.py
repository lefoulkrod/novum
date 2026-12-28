import shutil
from pathlib import Path
from typing import Any

from novum.files import append_line, read_lines


class Chats:
    """The files are the truth. No message is kept in memory, because the agent may edit them."""

    def __init__(self, folder: Path, log: Path) -> None:
        self._folder, self._log = folder, log
        self._used: dict[str, int] = {row["chat"]: row.get("tokens_in", 0) + row.get("tokens_out", 0) for row in read_lines(log, "chat")}

    def file(self, cid: str) -> Path:
        return self._folder / f"{cid}.jsonl"

    def _waiting_file(self, cid: str) -> Path:
        return self._folder / f"{cid}.waiting"

    def read(self, cid: str) -> list[dict[str, Any]]:
        return read_lines(self.file(cid), "role")

    def append(self, cid: str, message: dict[str, Any]) -> None:
        append_line(self.file(cid), message)

    def copy(self, source: str, cid: str) -> None:
        """Start a chat with all that another one holds."""
        shutil.copyfile(self.file(source), self.file(cid))

    def waiting(self, cid: str) -> list[dict[str, Any]]:
        """Messages the agent has not read yet."""
        return read_lines(self._waiting_file(cid), "role")

    def add_waiting(self, cid: str, message: dict[str, Any]) -> None:
        append_line(self._waiting_file(cid), message)

    def take_waiting(self, cid: str) -> None:
        """Move the waiting messages into the chat."""
        for m in self.waiting(cid):
            self.append(cid, m)
        self._waiting_file(cid).unlink(missing_ok=True)

    def ids(self) -> list[str]:
        """Every chat, the latest first."""
        times = {p.stem: p.stat().st_mtime for ext in ("waiting", "jsonl") for p in self._folder.glob(f"*.{ext}")}
        return sorted(times, key=times.__getitem__, reverse=True)

    def title(self, cid: str) -> str:
        first = (str(m.get("content")) for m in self.read(cid) + self.waiting(cid) if m["role"] == "user")
        return next(first, cid)[:60]

    def log_step(self, cid: str, cost: dict[str, Any]) -> None:
        self._used[cid] = cost["tokens_in"] + cost["tokens_out"]
        append_line(self._log, {"chat": cid, **cost})

    def used(self, cid: str) -> int:
        """How many tokens the last step took."""
        return self._used.get(cid, 0)

    def stats(self, cid: str) -> dict[str, float]:
        total: dict[str, float] = {"steps": 0, "tokens_in": 0, "tokens_out": 0, "seconds": 0}
        for row in read_lines(self._log, "chat"):
            if row.get("chat") == cid:
                total["steps"] += 1
                for k in ("tokens_in", "tokens_out", "seconds"):
                    total[k] = round(total[k] + row.get(k, 0), 1)
        return total
