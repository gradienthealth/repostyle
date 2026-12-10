"""RS086: one enum or type alias body defined twice in a package.

A whole-package rule: it collects each non-test module's top-level enums and
type aliases, public or private, and reports two whose bodies match within one
scope, whatever their names.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from repostyle._ast_helpers import is_type_alias, parse_annotation_string
from repostyle._shared import (
    find_config_file,
    is_test_file,
    parse_python,
    relative_to_pyproject,
)
from repostyle.rules._violation import RS_DUPLICATE_TYPE_DEFINITION, Violation
from repostyle.rules.naming._type_scopes import (
    listed_sites,
    type_alias_name,
    type_scope,
)

_ENUM_BASES = frozenset({"Enum", "StrEnum", "IntEnum", "Flag", "IntFlag", "ReprEnum"})


def check_duplicate_type_definition(
    files: Sequence[tuple[Path, str]],
) -> Iterator[tuple[Path, Violation]]:
    """Flags an enum or type alias whose body another definition repeats.

    Two top-level enums match when they name the same base classes and hold the
    same set of member names, each bound to the same value expression; member
    order does not matter. Two top-level type aliases, a `type` statement or a
    `TypeAlias` annotation, match when their type parameters and right-hand
    sides parse to the same expressions, so spacing, line breaks, and a quoted
    alias value do not matter. Names do not count, and private names are
    included: copies of one definition drift apart as each module edits its
    own, so keep one definition and import it. Each definition in a matching
    group is reported. Two definitions that match but mean different things,
    such as a clock and a jitter source that are both `Callable[[], float]`,
    keep both with a suppression that says so. The scope is the one RS075 uses:
    the top-level package, or a directory a `type-name-scopes` glob matches.
    Test modules and modules outside any package are skipped, as are an enum
    with no members and an alias that only renames another single name, such as
    `type SiteCode = str`, since such an alias exists to give one type a second
    meaning.
    """
    for definitions in _definitions_by_body(files).values():
        if len(definitions) < 2:
            continue
        for definition in definitions:
            others = [other for other in definitions if other is not definition]
            yield definition.path, definition.violation(others)


def _definitions_by_body(
    files: Sequence[tuple[Path, str]],
) -> dict[tuple[Path, str], list[_Definition]]:
    """Groups non-test modules' enums and aliases by scope and body.

    Each module reads its own nearest config file, as the per-file rules do.
    """
    by_body: dict[tuple[Path, str], list[_Definition]] = {}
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
            named = _body_key(node)
            if named is not None:
                name, body = named
                definition = _Definition(path, relative, node, name)
                by_body.setdefault((scope, body), []).append(definition)
    return by_body


@dataclass(frozen=True)
class _Definition:
    """One top-level enum or type alias."""

    path: Path
    """The defining module."""
    relative: str
    """That module's config-relative path."""
    node: ast.stmt
    """The class or alias statement."""
    name: str
    """The name the statement defines."""

    def violation(self, others: list[_Definition]) -> Violation:
        """Builds the finding on this definition, naming the others."""
        listed = listed_sites(
            [
                f"'{other.name}' at {other.relative}:{other.node.lineno}"
                for other in others
            ]
        )
        return Violation(
            self.node.lineno,
            self.node.col_offset + 1,
            RS_DUPLICATE_TYPE_DEFINITION,
            f"'{self.name}' repeats the definition of {listed}; keep one "
            + "definition and import it; see "
            + f"`repostyle explain {RS_DUPLICATE_TYPE_DEFINITION}`",
        )


def _body_key(node: ast.stmt) -> tuple[str, str] | None:
    """Returns a statement's defined name and comparable body, if it has one.

    The body key starts with the kind, so an enum never matches an alias.
    """
    if isinstance(node, ast.ClassDef):
        members = _enum_members(node)
        if not members:
            return None
        bases = sorted(str(_base_name(base)) for base in node.bases)
        return node.name, f"enum:{bases}:{sorted(members)}"
    name = type_alias_name(node)
    value = _alias_value(node)
    if name is None or value is None or isinstance(value, ast.Name | ast.Attribute):
        return None
    params = node.type_params if is_type_alias(node) else []
    return name, "alias:" + "".join(map(ast.dump, [*params, value]))


def _alias_value(node: ast.stmt) -> ast.expr | None:
    """Returns an alias statement's right-hand side, parsing a quoted one."""
    if is_type_alias(node) or (
        isinstance(node, ast.AnnAssign) and node.value is not None
    ):
        value = node.value
    else:
        return None
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return parse_annotation_string(value.value)
    return value


def _enum_members(node: ast.ClassDef) -> set[tuple[str, str]]:
    """Returns an enum class's member names and value dumps, empty otherwise.

    A member is a class-body assignment of a value to one name without a
    leading underscore; methods, nested classes, and sunder names are not.
    """
    if not any(_base_name(base) in _ENUM_BASES for base in node.bases):
        return set()
    members: set[tuple[str, str]] = set()
    for statement in node.body:
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target, value = statement.targets[0], statement.value
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            target, value = statement.target, statement.value
        else:
            continue
        if isinstance(target, ast.Name) and not target.id.startswith("_"):
            members.add((target.id, ast.dump(value)))
    return members


def _base_name(base: ast.expr) -> str | None:
    """Returns a base class's simple name, without a module qualifier."""
    if isinstance(base, ast.Name):
        return base.id
    if isinstance(base, ast.Attribute):
        return base.attr
    return None
