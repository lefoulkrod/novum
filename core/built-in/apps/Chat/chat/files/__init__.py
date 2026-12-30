"""Reading and writing small files, also when somebody else edits them at the same time."""
from ._files import Mark, Recent, append_line, mark, read_json, read_lines, tail

__all__ = ["Mark", "Recent", "append_line", "mark", "read_json", "read_lines", "tail"]
