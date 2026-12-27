"""Reading and writing small files, also when somebody else edits them at the same time."""
from ._files import append_line, read_lines, tail, write_json

__all__ = ["append_line", "read_lines", "tail", "write_json"]
