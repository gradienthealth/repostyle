"""Test-function naming rules."""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Final

from repostyle._ast_helpers import FunctionNode, walk_tree
from repostyle._config_files import find_config_file, repostyle_table
from repostyle._config_globs import matches_config_glob
from repostyle._config_values import string_list
from repostyle._paths import posix
from repostyle._python_source import parse_python
from repostyle.rules._violation import RS_TEST_NAMING, Violation

_TEST_NAME_PATTERN: Final = re.compile("^test_[A-Z][A-Za-z0-9]*_[A-Z][A-Za-z0-9]*$")
_TEST_NAMING_GLOBS_KEY: Final = "test-naming-globs"
_UNIT_TEST_PATH_FRAGMENT: Final = "tests/unit/"


def check_test_naming(path: Path, source: str) -> Iterator[Violation]:
    """Requires a unit test to match the house naming convention."""
    if not _is_in_test_naming_scope(path):
        return
    if path.name in {"conftest.py", "__init__.py"}:
        return
    tree = parse_python(path, source)
    if tree is None:
        return
    for node in walk_tree(tree):
        if not isinstance(node, FunctionNode):
            continue
        if not node.name.startswith("test_") or _TEST_NAME_PATTERN.match(node.name):
            continue
        yield Violation(
            node.lineno,
            node.col_offset + 1,
            RS_TEST_NAMING,
            f"test '{node.name}' must match `test_StateUnderTest_ExpectedBehavior`",
        )


def _is_in_test_naming_scope(path: Path) -> bool:
    """Reports whether `path` falls in the test-naming scope."""
    pyproject = find_config_file(path)
    table = repostyle_table(pyproject)
    if string_list(table, _TEST_NAMING_GLOBS_KEY):
        return matches_config_glob(path, pyproject, table, _TEST_NAMING_GLOBS_KEY)
    return _UNIT_TEST_PATH_FRAGMENT in posix(path)
