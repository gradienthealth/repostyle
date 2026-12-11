"""RS075: one public type name defined in two modules of a package.

A whole-package rule: it collects each non-test module's top-level public
classes and type aliases and reports a name that more than one of them defines
within one scope, by default the top-level package.
"""

import ast
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from repostyle._config_files import find_config_file
from repostyle._paths import relative_to_pyproject
from repostyle._python_source import is_test_file, parse_python
from repostyle.rules._violation import RS_DUPLICATE_TYPE_NAME, Violation
from repostyle.rules.naming._type_scopes import (
    listed_sites,
    type_alias_name,
    type_scope,
)


def check_duplicate_type_name(
    files: Sequence[tuple[Path, str]],
) -> Iterator[tuple[Path, Violation]]:
    """Flags a public type name that another module of its package defines.

    A top-level class, `type` statement, or `TypeAlias` annotation whose name
    has no leading underscore fires when another non-test module in the same
    scope defines the same name at top level, and each definition is reported.
    Two definitions of one name drift apart, and a reader or an import picks
    the wrong one: keep one definition and import it, or rename the one that
    means something else. A scope is the top-level package by default; each
    directory inside it that matches a `type-name-scopes` glob is a scope of
    its own, for a repository whose subpackages ship independently. A class
    that subclasses a base of its own name, such as a servicer over its
    generated stub, does not count. Test modules and modules outside any
    package are skipped.
    """
    if not files:
        return
    for (_, name), definitions in _definitions_by_name(files).items():
        if len(definitions) < 2:
            continue
        for definition in definitions:
            others = [other for other in definitions if other is not definition]
            yield definition.path, definition.violation(name, others)


def _definitions_by_name(
    files: Sequence[tuple[Path, str]],
) -> dict[tuple[Path, str], list[_Definition]]:
    """Groups non-test modules' public type definitions by scope and name.

    Each module reads its own nearest config file, as the per-file rules do.
    """
    by_name: dict[tuple[Path, str], list[_Definition]] = {}
    for path, source in files:
        config = find_config_file(path)
        relative = relative_to_pyproject(path, config)
        tree = parse_python(path, source)
        if not isinstance(tree, ast.Module) or is_test_file(Path(relative)):
            continue
        scope = type_scope(path, config)
        if scope is None:
            continue
        for node in tree.body:
            name = _defined_type_name(node)
            if name is not None and not name.startswith("_"):
                definition = _Definition(path, relative, node)
                by_name.setdefault((scope, name), []).append(definition)
    return by_name


@dataclass(frozen=True)
class _Definition:
    """One top-level definition of a public type name."""

    path: Path
    """The defining module."""
    relative: str
    """That module's config-relative path."""
    node: ast.stmt
    """The class or alias statement."""

    def violation(self, name: str, others: list[_Definition]) -> Violation:
        """Builds the finding on this definition, naming the others."""
        listed = listed_sites(
            [f"{other.relative}:{other.node.lineno}" for other in others],
            len(others),
        )
        return Violation(
            self.node.lineno,
            self.node.col_offset + 1,
            RS_DUPLICATE_TYPE_NAME,
            f"'{name}' is also defined at {listed}; keep one definition and "
            + "import it, or rename the one that means something else; see "
            + f"`repostyle explain {RS_DUPLICATE_TYPE_NAME}`",
        )


def _defined_type_name(node: ast.stmt) -> str | None:
    """Returns the type name a top-level statement defines, if any."""
    if isinstance(node, ast.ClassDef):
        return None if _extends_namesake(node) else node.name
    return type_alias_name(node)


def _extends_namesake(node: ast.ClassDef) -> bool:
    """Reports whether a class names a base with its own simple name.

    A generic base such as `base.Repository[Model]` counts by its origin.
    """
    for base in node.bases:
        origin = base.value if isinstance(base, ast.Subscript) else base
        if isinstance(origin, ast.Attribute) and origin.attr == node.name:
            return True
    return False
