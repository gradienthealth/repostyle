"""RS075: one public type name defined in two modules of a package.

A whole-package rule: it collects each non-test module's top-level public
classes and type aliases and reports a name that more than one of them defines
within one scope, by default the top-level package.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from repostyle._shared import (
    _is_test_file,
    _parse_python,
    _relative_to_pyproject,
    _repostyle_table,
    _string_list,
    find_config_file,
)
from repostyle.rules._violation import RS_DUPLICATE_TYPE_NAME, Violation

_TYPE_NAME_SCOPES_KEY = "type-name-scopes"
_LISTED_SITES = 3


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
        relative = _relative_to_pyproject(path, config)
        tree = _parse_python(path, source)
        if not isinstance(tree, ast.Module) or _is_test_file(Path(relative)):
            continue
        scope = _scope(path, config)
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
        sites = [f"{other.relative}:{other.node.lineno}" for other in others]
        listed = ", ".join(sites[:_LISTED_SITES])
        if len(sites) > _LISTED_SITES:
            listed += f", and {len(sites) - _LISTED_SITES} more"
        return Violation(
            self.node.lineno,
            self.node.col_offset + 1,
            RS_DUPLICATE_TYPE_NAME,
            f"'{name}' is also defined at {listed}; keep one definition and "
            f"import it, or rename the one that means something else; see "
            f"`repostyle explain {RS_DUPLICATE_TYPE_NAME}`",
        )


def _defined_type_name(node: ast.stmt) -> str | None:
    """Returns the type name a top-level statement defines, if any."""
    if isinstance(node, ast.ClassDef):
        return None if _extends_namesake(node) else node.name
    type_alias = getattr(ast, "TypeAlias", None)
    if type_alias is not None and isinstance(node, type_alias):
        return node.name.id
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        note = node.annotation
        note_name = note.attr if isinstance(note, ast.Attribute) else None
        if isinstance(note, ast.Name):
            note_name = note.id
        if note_name == "TypeAlias":
            return node.target.id
    return None


def _extends_namesake(node: ast.ClassDef) -> bool:
    """Reports whether a class names a base with its own simple name.

    A generic base such as `base.Repository[Model]` counts by its origin.
    """
    for base in node.bases:
        origin = base.value if isinstance(base, ast.Subscript) else base
        if isinstance(origin, ast.Attribute) and origin.attr == node.name:
            return True
    return False


def _scope(path: Path, config: Path | None) -> Path | None:
    """Returns the directory whose modules share type names, `None` for none.

    The scope is the module's top-level package below the config file's
    directory, or the shallowest directory inside that package, the package
    included, that matches a `type-name-scopes` glob.
    """
    root = config.parent.resolve() if config is not None else None
    package = _top_package(path, root)
    if package is None:
        return None
    globs = _string_list(_repostyle_table(config), _TYPE_NAME_SCOPES_KEY)
    inner = path.resolve().parent.relative_to(package)
    for directory in [*reversed(inner.parents), inner]:
        candidate = package / directory
        relative = _relative_to_pyproject(candidate, config)
        if any(fnmatch(relative, glob) for glob in globs):
            return candidate
    return package


def _top_package(path: Path, root: Path | None) -> Path | None:
    """Returns the outermost package holding a module, below `root`, if any.

    A repository root that carries an `__init__.py` is not itself a package
    here, so each top-level directory under it stays its own scope.
    """
    top = path.resolve().parent
    if top == root or not (top / "__init__.py").exists():
        return None
    while top.parent != root and (top.parent / "__init__.py").exists():
        top = top.parent
    return top
