"""Type-annotation shape rule: warn when a type nests subscripts too deeply.

A subscripted generic buried two deep inside others (`dict[str,
tuple[list[int], str]]`) packs a data structure into a signature that a reader
has to unpack in their head every time they meet it. Past two levels of nesting
the annotation is usually standing in for a type that wants a name -- a
`TypeAlias`, a `NamedTuple`, or a dataclass -- so the depth is a smell worth a
second look rather than a defect, and the rule warns rather than fails. A
two-level `Iterator[tuple[...]]` or `Callable[..., Iterator[...]]` is idiomatic
and left alone.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

from repostyle._ast_helpers import FunctionNode, is_type_alias
from repostyle._bindings import binding_counts
from repostyle._shared import parse_python, walk_tree
from repostyle.rules._violation import RS_DEEPLY_NESTED_TYPE, Violation
from repostyle.rules.records._record_imports import (
    module_level_statements,
)

# Two levels of subscripting (`Iterator[tuple[Path, str]]`, `dict[str,
# list[int]]`) is idiomatic and reads at a glance; the warning fires only once
# a third subscript nests inside the second. Every `ast.Subscript` layer counts
# the same -- there is no exemption for `tuple` or `Callable`, since a nested
# generic is as hard to read whatever wraps it. A PEP 604 `X | Y` union is an
# `ast.BinOp` rather than a subscript, so it adds no level of its own.
_TYPE_NESTING_LIMIT = 2

# The old-style spelling `X: TypeAlias = <type>` puts the aliased type in the
# assignment's value, not its annotation, so the value is inspected when the
# annotation is this marker rather than a real type.
_TYPE_ALIAS_MARKER = "TypeAlias"

_TYPING_MODULES = frozenset({"typing", "typing_extensions"})


def check_deeply_nested_type(path: Path, source: str) -> Iterator[Violation]:
    """Flags a type annotation that nests subscripted generics too deeply.

    Every `ast.Subscript` layer counts one level of depth except an outer
    `Final[...]` qualifier resolved from a single-binding module-level import
    of `typing`/`typing_extensions`, which marks binding constancy rather than
    adding a generic layer. An annotation nesting subscripts past the limit of
    two -- `list[tuple[int, list[str]]]`, `dict[str, tuple[Callable[..., None],
    ...]]` -- is reported at its opening node as a warning. The check covers a
    parameter annotation, a return annotation, a variable annotation, and a
    `TypeAlias` value, in both its old-style and PEP 695 spellings. The remedy
    is to name the buried type as a `TypeAlias`, `NamedTuple`, or dataclass and
    reference the name instead.
    """
    tree = parse_python(path, source)
    if not isinstance(tree, ast.Module):
        return
    final_imports: tuple[frozenset[str], frozenset[str]] | None = None
    for annotation in _annotation_roots(tree):
        # Unwrapping `Final` only lowers the depth, so the module's imports are
        # resolved once an annotation is deep enough to need it.
        if _subscript_depth(annotation) <= _TYPE_NESTING_LIMIT:
            continue
        if final_imports is None:
            final_imports = _unique_final_imports(tree)
        depth = _subscript_depth(_unwrap_outer_final(annotation, *final_imports))
        if depth > _TYPE_NESTING_LIMIT:
            yield Violation(
                annotation.lineno,
                annotation.col_offset + 1,
                RS_DEEPLY_NESTED_TYPE,
                f"type annotation nests subscripts {depth} levels deep; over "
                + f"the limit of {_TYPE_NESTING_LIMIT}, extract a named type (a "
                + "TypeAlias, NamedTuple, or dataclass)",
            )


def _annotation_roots(tree: ast.AST) -> Iterator[ast.expr]:
    """Yields the top-level type expression of each annotated position."""
    for node in walk_tree(tree):
        yield from _node_annotation_roots(node)


def _node_annotation_roots(node: ast.AST) -> Iterator[ast.expr]:
    """Yields the type expressions a single node annotates, if any."""
    if isinstance(node, ast.arg) and node.annotation is not None:
        yield node.annotation
    elif isinstance(node, FunctionNode):
        if node.returns is not None:
            yield node.returns
    elif isinstance(node, ast.AnnAssign):
        root = _alias_value_or_annotation(node)
        if root is not None:
            yield root
    elif is_type_alias(node):
        yield node.value


def _alias_value_or_annotation(node: ast.AnnAssign) -> ast.expr | None:
    """Returns the type an annotated assignment carries, or `None`.

    An `X: TypeAlias = <type>` alias carries its type in the value; every other
    annotated assignment carries it in the annotation. A bare `x: int` with no
    value is still the type in the annotation.
    """
    if _is_type_alias_marker(node.annotation) and node.value is not None:
        return node.value
    return node.annotation


def _is_type_alias_marker(node: ast.expr) -> bool:
    """Reports whether an annotation is a plain/dotted `TypeAlias` marker."""
    if isinstance(node, ast.Name):
        return node.id == _TYPE_ALIAS_MARKER
    return isinstance(node, ast.Attribute) and node.attr == _TYPE_ALIAS_MARKER


def _subscript_depth(node: ast.AST) -> int:
    """Returns the deepest run of nested `ast.Subscript` nodes in a subtree."""
    deepest_child = max(
        (_subscript_depth(child) for child in ast.iter_child_nodes(node)),
        default=0,
    )
    if isinstance(node, ast.Subscript):
        return deepest_child + 1
    return deepest_child


def _unique_final_imports(tree: ast.Module) -> tuple[frozenset[str], frozenset[str]]:
    """Returns single-binding module `Final` names and `typing` modules."""
    counts = binding_counts(tree.body)
    final_names: set[str] = set()
    typing_modules: set[str] = set()
    for stmt in module_level_statements(tree):
        if (
            isinstance(stmt, ast.ImportFrom)
            and stmt.level == 0
            and stmt.module in _TYPING_MODULES
        ):
            final_names.update(
                alias.asname or "Final"
                for alias in stmt.names
                if alias.name == "Final" and counts[alias.asname or "Final"] == 1
            )
        elif isinstance(stmt, ast.Import):
            typing_modules.update(
                alias.asname or alias.name
                for alias in stmt.names
                if alias.name in _TYPING_MODULES
                and counts[alias.asname or alias.name] == 1
            )
    return frozenset(final_names), frozenset(typing_modules)


def _unwrap_outer_final(
    annotation: ast.expr,
    final_names: frozenset[str],
    typing_modules: frozenset[str],
) -> ast.expr:
    """Strips one outer `Final[...]` wrapper from a unique module import."""
    if not isinstance(annotation, ast.Subscript):
        return annotation
    target = annotation.value
    if isinstance(target, ast.Name) and target.id in final_names:
        return annotation.slice
    if (
        isinstance(target, ast.Attribute)
        and target.attr == "Final"
        and isinstance(target.value, ast.Name)
        and target.value.id in typing_modules
    ):
        return annotation.slice
    return annotation
