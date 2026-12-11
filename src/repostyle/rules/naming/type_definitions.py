"""RS086: one enum or type alias body defined twice in a package.

A whole-package rule: it collects each non-test module's top-level enums and
type aliases, public or private, and reports two whose bodies match within one
scope, whatever their names.
"""

import ast
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from repostyle._ast_helpers import is_type_alias, parse_annotation_string
from repostyle._config_files import find_config_file
from repostyle._paths import relative_to_pyproject
from repostyle._python_source import is_test_file, parse_python
from repostyle.rules._violation import RS_DUPLICATE_TYPE_DEFINITION, Violation
from repostyle.rules.naming._type_scopes import (
    is_type_alias_annotation,
    listed_sites,
    type_alias_name,
    type_scope,
)

_ENUM_BASES = frozenset({"Enum", "StrEnum", "IntEnum", "Flag", "IntFlag", "ReprEnum"})
_ENUM_MODULE = "enum"
_ENUM_PREFIX = "enum."
_LISTED = 3
_STANDARD_ENUMS = frozenset(_ENUM_PREFIX + base for base in _ENUM_BASES)
_UNREADABLE_STATEMENTS = (
    ast.If,
    ast.Try,
    ast.TryStar,
    ast.For,
    ast.While,
    ast.With,
    ast.Match,
    ast.AugAssign,
)
_IGNORE_NAME = "_ignore_"


def check_duplicate_type_definition(
    files: Sequence[tuple[Path, str]],
) -> Iterator[tuple[Path, Violation]]:
    """Flags an enum or type alias whose body another definition repeats.

    Two top-level enums match when they name the same base classes, in order,
    and declare the same member names in the same order, each bound to the same
    value expression; a standard enum base matches however the module imports
    it. An enum is skipped when a class-body condition, `_ignore_`, tuple
    unpacking, or an augmented assignment decides its members. Two top-level
    type aliases, a `type` statement or a `TypeAlias` annotation, match when
    their type parameters and right-hand sides parse to the same expressions,
    so spacing, line breaks, and quoting do not matter. Names do not count, and
    private names are included: copies of one definition drift apart as each
    module edits its own, so keep one definition and import it. Each definition
    in a matching group is reported. Two definitions that match but mean
    different things, such as a clock and a jitter source that are both
    `Callable[[], float]`, keep both with a suppression that says so. The scope
    is the one RS075 uses: the top-level package, or a directory a
    `type-name-scopes` glob matches. Test modules and modules outside any
    package are skipped, as are an enum with no members, a definition too deep
    or large to compare, and an alias that only renames another single name,
    such as `type SiteCode = str`, since such an alias exists to give one type
    a second meaning. Bases other than the standard enums compare by their
    source text, and `TypeAlias` is recognized only under that name.
    """
    for definitions in _definitions_by_body(files).values():
        if len(definitions) < 2:
            continue
        for definition in definitions:
            yield definition.path, definition.violation(definitions)


def _definitions_by_body(
    files: Sequence[tuple[Path, str]],
) -> dict[tuple[Path, str], list[_Definition]]:
    """Groups non-test modules' enums and aliases by scope and body.

    Each module reads its own nearest config file, as the per-file rules do,
    and a module reached through two paths, such as a symlink, counts once.
    """
    by_body: dict[tuple[Path, str], list[_Definition]] = {}
    seen: set[Path] = set()
    for path, source in files:
        resolved = path.resolve()
        config = find_config_file(path)
        relative = relative_to_pyproject(path, config)
        tree = parse_python(path, source)
        if resolved in seen or not isinstance(tree, ast.Module):
            continue
        seen.add(resolved)
        scope = type_scope(path, config)
        if scope is None or is_test_file(Path(relative)):
            continue
        enum_names = _enum_names(tree)
        for node in tree.body:
            try:
                named = _body_key(node, enum_names)
            except (RecursionError, ValueError):
                continue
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

    def violation(self, group: Sequence[_Definition]) -> Violation:
        """Builds the finding on this definition, naming others in its group.

        Only the first few others are formatted, so a large group costs no more
        per finding than a small one.
        """
        others = [other for other in group[: _LISTED + 1] if other is not self]
        listed = listed_sites(
            [
                f"'{other.name}' at {other.relative}:{other.node.lineno}"
                for other in others[:_LISTED]
            ],
            len(group) - 1,
        )
        return Violation(
            self.node.lineno,
            self.node.col_offset + 1,
            RS_DUPLICATE_TYPE_DEFINITION,
            f"'{self.name}' repeats the definition of {listed}; keep one "
            + "definition and import it; see "
            + f"`repostyle explain {RS_DUPLICATE_TYPE_DEFINITION}`",
        )


def _body_key(node: ast.stmt, enum_names: Mapping[str, str]) -> tuple[str, str] | None:
    """Returns a statement's defined name and comparable body, if it has one.

    The body key starts with the kind, so an enum never matches an alias. A
    very deep expression raises `RecursionError`, and an integer literal past
    the interpreter's digit limit raises `ValueError`.
    """
    if isinstance(node, ast.ClassDef):
        bases = [_base_name(base, enum_names) for base in node.bases]
        if not _STANDARD_ENUMS.intersection(bases):
            return None
        members = _enum_members(node)
        if not members:
            return None
        return node.name, f"enum:{bases}:{members}"
    name = _alias_name(node)
    value = _alias_value(node)
    if name is None or value is None or isinstance(value, ast.Name | ast.Attribute):
        return None
    params = node.type_params if is_type_alias(node) else []
    return name, "alias:" + "".join(map(ast.dump, [*params, value]))


def _alias_name(node: ast.stmt) -> str | None:
    """Returns the name an alias binds, reading a quoted `TypeAlias` too."""
    name = type_alias_name(node)
    if name is not None or not isinstance(node, ast.AnnAssign):
        return name
    note = node.annotation
    if not isinstance(node.target, ast.Name) or not isinstance(note, ast.Constant):
        return None
    parsed = (
        parse_annotation_string(note.value) if isinstance(note.value, str) else None
    )
    if parsed is not None and is_type_alias_annotation(parsed):
        return node.target.id
    return None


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


def _base_name(base: ast.expr, enum_names: Mapping[str, str]) -> str:
    """Returns a base class's source, with a standard enum base as `enum.X`."""
    if isinstance(base, ast.Name) and base.id in enum_names:
        return _ENUM_PREFIX + enum_names[base.id]
    if (
        isinstance(base, ast.Attribute)
        and isinstance(base.value, ast.Name)
        and enum_names.get(base.value.id) == _ENUM_MODULE
        and base.attr in _ENUM_BASES
    ):
        return _ENUM_PREFIX + base.attr
    return ast.unparse(base)


def _enum_members(node: ast.ClassDef) -> list[tuple[str, str]] | None:
    """Returns an enum's member names and value dumps in declaration order.

    A member is a class-body assignment to a name that is neither dunder,
    sunder, nor name-mangled, each target of a chained assignment included.
    Order matters, since `auto()` numbers members by position. Returns `None`
    when the members cannot be read off the body: a statement such as an `if`
    decides which exist, `_ignore_` drops some, a tuple unpacks into several,
    or an augmented assignment changes a value.
    """
    members: list[tuple[str, str]] = []
    for statement in node.body:
        if isinstance(statement, _UNREADABLE_STATEMENTS):
            return None
        if isinstance(statement, ast.Assign):
            targets, value = statement.targets, statement.value
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            targets, value = [statement.target], statement.value
        else:
            continue
        names = [target.id for target in targets if isinstance(target, ast.Name)]
        if len(names) < len(targets) or _IGNORE_NAME in names:
            return None
        dumped = ast.dump(value)
        members.extend((name, dumped) for name in names if _is_member_name(name))
    return members


def _enum_names(tree: ast.Module) -> dict[str, str]:
    """Maps the names a module binds to the `enum` module and its enum bases.

    A bare enum base name maps to itself, so `StrEnum` reads as the standard
    one without its import; the `enum` module maps to `_ENUM_MODULE`.
    """
    names = {base: base for base in _ENUM_BASES} | {_ENUM_MODULE: _ENUM_MODULE}
    for statement in tree.body:
        if isinstance(statement, ast.ImportFrom) and statement.module == _ENUM_MODULE:
            names |= {
                alias.asname or alias.name: alias.name
                for alias in statement.names
                if alias.name in _ENUM_BASES
            }
        elif isinstance(statement, ast.Import):
            names |= {
                alias.asname: _ENUM_MODULE
                for alias in statement.names
                if alias.name == _ENUM_MODULE and alias.asname is not None
            }
    return names


def _is_member_name(name: str) -> bool:
    """Reports whether a class-body name becomes an enum member."""
    is_sunder = len(name) > 2 and name.startswith("_") and name.endswith("_")
    return not name.startswith("__") and not is_sunder
