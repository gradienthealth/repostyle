"""What RS075 and RS086 share: type alias names, scopes, and site lists."""

import ast
from collections.abc import Sequence
from fnmatch import fnmatch
from pathlib import Path

from repostyle._ast_helpers import is_type_alias
from repostyle._config_files import repostyle_table
from repostyle._config_values import string_list
from repostyle._paths import relative_to_pyproject

_TYPE_NAME_SCOPES_KEY = "type-name-scopes"
_LISTED_SITES = 3


def type_scope(path: Path, config: Path | None) -> Path | None:
    """Returns the directory whose modules share type definitions, if any.

    The scope is the module's top-level package below the config file's
    directory, or the shallowest directory inside that package, the package
    included, that matches a `type-name-scopes` glob. A module outside any
    package has no scope.
    """
    root = config.parent.resolve() if config is not None else None
    package = _top_package(path, root)
    if package is None:
        return None
    globs = string_list(repostyle_table(config), _TYPE_NAME_SCOPES_KEY)
    inner = path.resolve().parent.relative_to(package)
    for directory in [*reversed(inner.parents), inner]:
        candidate = package / directory
        relative = relative_to_pyproject(candidate, config)
        if any(fnmatch(relative, glob) for glob in globs):
            return candidate
    return package


def type_alias_name(node: ast.stmt) -> str | None:
    """Returns the name a `type` statement or `TypeAlias` annotation binds."""
    if is_type_alias(node):
        return node.name.id
    if (
        isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and is_type_alias_annotation(node.annotation)
    ):
        return node.target.id
    return None


def is_type_alias_annotation(note: ast.expr) -> bool:
    """Reports whether an annotation names `TypeAlias`, bare or qualified."""
    if isinstance(note, ast.Attribute):
        return note.attr == "TypeAlias"
    return isinstance(note, ast.Name) and note.id == "TypeAlias"


def listed_sites(sites: Sequence[str], total: int) -> str:
    """Joins the first few of `total` sites and counts the rest, for a message.

    Only the first few entries of `sites` are read, so a caller may pass just
    those.
    """
    listed = ", ".join(sites[:_LISTED_SITES])
    if total > _LISTED_SITES:
        listed += f", and {total - _LISTED_SITES} more"
    return listed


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
