"""Port rules: ports hold only contracts, and contracts live in ports.

RS006 keeps implementation names out of port modules. RS084 keeps the other
direction: an application module outside the ports declares no `Protocol`, so
every contract the application depends on is found in one place.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

from repostyle._ast_helpers import walk_tree
from repostyle._config_files import find_config_file, repostyle_table
from repostyle._config_globs import matches_config_glob
from repostyle._paths import relative_to_pyproject
from repostyle._python_source import is_test_file, parse_python
from repostyle.rules._violation import (
    RS_PORT_NO_IMPLEMENTATION,
    RS_PROTOCOL_OUTSIDE_PORTS,
    Violation,
)

_PORT_IMPLEMENTATION_TOKENS: tuple[str, ...] = (
    "bigquery",
    "boto3",
    "httpx",
    "psycopg",
    "sqlalchemy",
)
# An implementation token paired with the word-boundary pattern matching it
_TokenPattern = tuple[str, re.Pattern[str]]
_PORT_TOKEN_PATTERNS: tuple[_TokenPattern, ...] = tuple(
    (token, re.compile(rf"\b{re.escape(token)}\b", re.IGNORECASE))
    for token in _PORT_IMPLEMENTATION_TOKENS
)

_APPLICATION_SEGMENT = "application"
_PORT_PATH_FRAGMENT = "application/ports/"
_PROTOCOL_MODULES: frozenset[str] = frozenset({"typing", "typing_extensions"})
_PORT_PATH_GLOBS_KEY = "port-path-globs"


def check_port_no_implementation(path: Path, source: str) -> Iterator[Violation]:
    """Port files must not name specific implementation libraries.

    Scoped to the `application/ports/` path fragment of a hexagonal layout by
    default, and to `port-path-globs` when a repo sets that key, so a repo
    whose ports sit elsewhere states its own layout.
    """
    if not _is_in_port_scope(path):
        return
    tree = parse_python(path, source)
    if tree is None:
        return
    for node in walk_tree(tree):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        for token, pattern in _PORT_TOKEN_PATTERNS:
            if pattern.search(node.value):
                yield Violation(
                    node.lineno,
                    node.col_offset + 1,
                    RS_PORT_NO_IMPLEMENTATION,
                    f"port file names '{token}'; describe contract, not implementation",
                )


def check_protocol_outside_ports(path: Path, source: str) -> Iterator[Violation]:
    """Flags a `Protocol` declared in an application module outside the ports.

    Reports a class whose bases include `Protocol`, `Protocol[...]`, or
    `typing.Protocol` (also from `typing_extensions`) in a non-test Python
    module under an `application` directory that RS006's port scope does not
    cover. A use case that declares the interface it depends on hides that
    dependency from readers of the ports, and the next use case needing the
    same interface tends to declare it again. Infrastructure modules are not
    checked, since a narrow `Protocol` over a third-party client is fine there.
    """
    if path.suffix != ".py" or is_test_file(path) or path.name == "conftest.py":
        return
    directories = _relative_parts(path)[:-1]
    if _APPLICATION_SEGMENT not in directories or _is_in_port_scope(path):
        return
    tree = parse_python(path, source)
    if tree is None:
        return
    names, modules = _protocol_spellings(tree)
    for node in walk_tree(tree):
        if isinstance(node, ast.ClassDef) and any(
            _is_protocol_base(base, names, modules) for base in node.bases
        ):
            yield Violation(
                node.lineno,
                node.col_offset + 1,
                RS_PROTOCOL_OUTSIDE_PORTS,
                f"move Protocol '{node.name}' into a port module; "
                + "application code outside the ports declares no contracts",
            )


def _is_in_port_scope(path: Path) -> bool:
    """Reports whether `path` falls in RS006's port scope.

    Setting `port-path-globs` replaces the default `application/ports/` path
    fragment rather than extending it, even with an empty list, so a repo
    states its whole port layout in one place. The fragment is matched against
    the path relative to the config file, so a checkout's own location never
    counts.
    """
    pyproject = find_config_file(path)
    table = repostyle_table(pyproject)
    if _PORT_PATH_GLOBS_KEY in table:
        return matches_config_glob(path, pyproject, table, _PORT_PATH_GLOBS_KEY)
    return _PORT_PATH_FRAGMENT in "/" + "/".join(_relative_parts(path))


def _is_protocol_base(
    base: ast.expr, names: frozenset[str], modules: frozenset[str]
) -> bool:
    """Reports whether a class base is the typing `Protocol`."""
    target = base.value if isinstance(base, ast.Subscript) else base
    if isinstance(target, ast.Name):
        return target.id in names
    return (
        isinstance(target, ast.Attribute)
        and target.attr == "Protocol"
        and isinstance(target.value, ast.Name)
        and target.value.id in modules
    )


def _protocol_spellings(tree: ast.Module) -> tuple[frozenset[str], frozenset[str]]:
    """Returns the names bound to `Protocol` and to the typing modules.

    Reads module-level `from typing import Protocol [as P]` and `import typing
    [as t]`, from `typing_extensions` too, so a `Protocol` imported from a
    project module is not mistaken for the typing one.
    """
    names: set[str] = set()
    modules: set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom) and stmt.module in _PROTOCOL_MODULES:
            names.update(
                alias.asname or alias.name
                for alias in stmt.names
                if alias.name == "Protocol"
            )
        elif isinstance(stmt, ast.Import):
            modules.update(
                alias.asname or alias.name
                for alias in stmt.names
                if alias.name in _PROTOCOL_MODULES
            )
    return frozenset(names), frozenset(modules)


def _relative_parts(path: Path) -> tuple[str, ...]:
    """Returns the path components of `path` relative to its config file."""
    return tuple(relative_to_pyproject(path, find_config_file(path)).split("/"))
