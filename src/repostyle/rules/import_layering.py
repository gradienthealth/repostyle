"""Layering rule: a file may not import a source its layer forbids.

The bans are config-driven, so each repo expresses its own layering boundaries
instead of the rule hardcoding one; with no configured table the rule reports
nothing.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Set
from fnmatch import fnmatch
from functools import lru_cache
from pathlib import Path

from repostyle._shared import (
    find_config_file,
    is_str_mapping,
    is_str_sequence,
    parse_python,
    relative_to_pyproject,
    repostyle_table,
    walk_tree,
)
from repostyle.rules._violation import RS_BANNED_IMPORT_BY_PATH, Violation


def check_banned_import_by_path(path: Path, source: str) -> Iterator[Violation]:
    """A file may not import a source its layer's config forbids.

    A relative import is left to the no-relative-imports rule; only absolute
    imports are matched against the banned sources configured for a glob the
    file's path falls under.
    """
    pyproject = find_config_file(path)
    if pyproject is None:
        return
    relative = relative_to_pyproject(path, pyproject)
    banned = {
        source_name
        for glob, sources in _banned_imports(pyproject)
        if fnmatch(relative, glob)
        for source_name in sources
    }
    if not banned:
        return
    tree = parse_python(path, source)
    if tree is None:
        return
    for node in walk_tree(tree):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        for name in _imported_sources(node, banned):
            if _is_banned(name, banned):
                yield Violation(
                    node.lineno,
                    node.col_offset + 1,
                    RS_BANNED_IMPORT_BY_PATH,
                    f"import of '{name}' is banned for this path; it crosses a "
                    + "layering boundary the repo's config forbids",
                )


# A banned-import rule: a path `glob` and the module sources it forbids
_BannedImportRule = tuple[str, frozenset[str]]


@lru_cache(maxsize=128)
def _banned_imports(pyproject: Path) -> tuple[_BannedImportRule, ...]:
    """Reads the `banned-imports` glob-to-sources table from `pyproject`.

    Raises:
        ValueError: When `banned-imports` is not a table or any glob maps to
            something other than a list of strings.
    """
    table = repostyle_table(pyproject).get("banned-imports")
    if table is None:
        return ()
    if not is_str_mapping(table):
        message = (
            f"invalid `banned-imports` value {table!r}: expected a table "
            + "mapping path globs to arrays of module names"
        )
        raise ValueError(message)
    rules: list[_BannedImportRule] = []
    for glob, sources in table.items():
        if not is_str_sequence(sources):
            message = (
                f"invalid `banned-imports` entry for {glob!r}: "
                + "expected an array of module name strings"
            )
            raise ValueError(message)
        rules.append((glob, frozenset(sources)))
    return tuple(rules)


def _imported_sources(node: ast.AST, banned: Set[str]) -> Iterator[str]:
    """Yields the absolute module names an import statement names.

    `from pkg import name` names `pkg` itself when `pkg` is banned, so the
    statement reports once; otherwise it names each `pkg.name`, which catches
    `from google.cloud import bigquery` under a `google.cloud.bigquery` ban.
    """
    if isinstance(node, ast.Import):
        for alias in node.names:
            yield alias.name
    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
        if _is_banned(node.module, banned):
            yield node.module
            return
        for alias in node.names:
            yield f"{node.module}.{alias.name}"


def _is_banned(name: str, banned: Set[str]) -> bool:
    """Reports whether dotted module `name` is a banned source or under one."""
    return any(name == source or name.startswith(f"{source}.") for source in banned)
