"""Path-to-text conversion with no repostyle dependencies."""

from __future__ import annotations

from pathlib import Path


def posix(path: Path) -> str:
    """Returns `path` as text with every backslash replaced by a slash.

    The replacement is literal on every platform, so a POSIX file name that
    contains a backslash also comes back with a slash.
    """
    return str(path).replace("\\", "/")
