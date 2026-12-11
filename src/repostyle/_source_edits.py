"""Line-level support shared by the `--fix` rewriters."""

from collections.abc import Sequence
from typing import Final

EMPTY_LINES: Final[frozenset[int]] = frozenset()


def join_source_lines(source: str, lines: Sequence[str]) -> str:
    """Rejoins edited `lines`, keeping the line endings of `source`.

    The source's newline style and its final-newline presence are carried over,
    so a fixer that splits with `splitlines` and rewrites a few lines does not
    churn the file's endings.
    """
    newline = "\r\n" if "\r\n" in source else "\n"
    rejoined = newline.join(lines)
    return rejoined + newline if source.endswith("\n") else rejoined
