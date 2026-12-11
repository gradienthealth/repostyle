"""Parses Python sources and recognizes Python test modules."""

import ast
from pathlib import Path

from repostyle.languages import PYTHON
from repostyle.languages import parse_python as _parse_python_source


def is_test_file(path: Path) -> bool:
    """Reports whether a path is a Python test module."""
    return PYTHON.is_test_file(path)


def parse_python(path: Path, source: str) -> ast.Module | None:
    """Returns the parsed module of a Python `source`, `None` otherwise."""
    if path.suffix != ".py":
        return None
    return _parse_python_source(source)
