"""Path-to-text conversion with no repostyle dependencies."""

from pathlib import Path


def relative_to_pyproject(path: Path, pyproject: Path | None) -> str:
    """Returns `path` as a POSIX path relative to the pyproject's directory.

    Falls back to the path as written when there is no pyproject or `path` lies
    outside its directory, so the result is always a usable relative string.
    """
    if pyproject is None:
        return posix(path)
    try:
        return posix(path.resolve().relative_to(pyproject.parent))
    except ValueError:
        return posix(path)


def posix(path: Path) -> str:
    """Returns `path` as text with every backslash replaced by a slash.

    The replacement is literal on every platform, so a POSIX file name that
    contains a backslash also comes back with a slash.
    """
    return str(path).replace("\\", "/")
