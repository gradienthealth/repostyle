"""Shared helpers for Python syntax trees and identifiers."""

import ast
import re
from collections.abc import Iterator
from typing import Final, TypeGuard, cast

from repostyle._scan import scan_cached

_ANNOTATION_PARSE_ERRORS = (
    SyntaxError,
    ValueError,
    UnicodeError,
    RecursionError,
    MemoryError,
)

# A function or method definition, sync or async
FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef

FUNCTION_NODES: Final = (ast.FunctionDef, ast.AsyncFunctionDef)

COMPREHENSION_NODES: Final = (
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)

# A comprehension, which opens its own scope
ComprehensionNode = ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp

# A definition that opens a function or class scope
ScopeDefNode = FunctionNode | ast.ClassDef

# The definitions that open a function or class scope
SCOPE_DEF_NODES: Final = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

# The nodes whose fields hold statement lists
STATEMENT_HOLDERS: Final = (ast.stmt, ast.excepthandler, ast.match_case)

_TEST_CLASS_PATTERN: Final = re.compile(r"^Test([A-Z_]|$)")


def bare_target_names(target: ast.expr) -> Iterator[str]:
    """Yields the bare `Name` identifiers an assignment target binds."""
    for leaf in unpack_target(target):
        if isinstance(leaf, ast.Name):
            yield leaf.id


def definition_header_nodes(node: ast.AST) -> tuple[ast.AST, ...]:
    """Returns the header expressions a definition evaluates outside its body.

    These are a function's or lambda's decorators and defaults, and a class's
    decorators, bases, and keywords. Annotations are not included, and any
    other node has none.
    """
    if isinstance(node, FUNCTION_NODES):
        kw_defaults = [d for d in node.args.kw_defaults if d is not None]
        return (*node.decorator_list, *node.args.defaults, *kw_defaults)
    if isinstance(node, ast.Lambda):
        kw_defaults = [d for d in node.args.kw_defaults if d is not None]
        return (*node.args.defaults, *kw_defaults)
    if isinstance(node, ast.ClassDef):
        return (*node.decorator_list, *node.bases, *node.keywords)
    return ()


def has_decorator(node: ScopeDefNode, names: frozenset[str] | set[str]) -> bool:
    """Reports whether the definition carries a decorator named in `names`.

    Matches both the bare (`@override`) and dotted (`@typing.override`) forms,
    comparing only the final attribute name, and sees through a decorator call
    (`@cache()`) to the name it applies.
    """
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if isinstance(target, ast.Name) and target.id in names:
            return True
        if isinstance(target, ast.Attribute) and target.attr in names:
            return True
    return False


def import_bound_names(node: ast.Import | ast.ImportFrom) -> Iterator[str]:
    """Yields the local names bound by an `import` or `from ... import`."""
    if isinstance(node, ast.Import):
        for alias in node.names:
            yield (alias.asname or alias.name).split(".")[0]
        return
    for alias in node.names:
        if alias.name != "*":
            yield alias.asname or alias.name


def is_dunder(name: str) -> bool:
    """Reports whether a name is a double-underscore special name."""
    return name.startswith("__") and name.endswith("__")


def is_star_import(node: ast.AST) -> bool:
    """Reports whether `node` is a `from ... import *` statement."""
    return isinstance(node, ast.ImportFrom) and any(
        alias.name == "*" for alias in node.names
    )


def is_string_statement(statement: ast.AST | None) -> bool:
    """Reports whether `statement` is a bare string literal statement."""
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def is_type_alias(node: ast.AST) -> TypeGuard[ast.TypeAlias]:
    """Reports whether `node` is a PEP 695 `type` statement."""
    return isinstance(node, ast.TypeAlias)


def is_type_param(
    node: ast.AST,
) -> TypeGuard[ast.TypeVar | ast.ParamSpec | ast.TypeVarTuple]:
    """Reports whether `node` is a PEP 695 type parameter."""
    return isinstance(node, ast.TypeVar | ast.ParamSpec | ast.TypeVarTuple)


def parse_annotation_string(text: str) -> ast.expr | None:
    """Parses a stringified type annotation, returning `None` on failure."""
    try:
        return ast.parse(text, mode="eval").body
    except _ANNOTATION_PARSE_ERRORS:
        return None


def root_name(node: ast.Attribute) -> str | None:
    """Returns the leftmost `Name` identifier of a dotted attribute chain."""
    current: ast.expr = node.value
    while isinstance(current, ast.Attribute):
        current = current.value
    return current.id if isinstance(current, ast.Name) else None


def simple_name(node: ast.expr) -> str | None:
    """Returns the final identifier of a `Name` or `Attribute` expression."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def unpack_target(target: ast.expr) -> Iterator[ast.expr]:
    """Unpacks tuple, list, and starred assignment targets to leaf nodes."""
    pending: list[ast.expr] = [target]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.Tuple | ast.List):
            pending.extend(reversed(current.elts))
        elif isinstance(current, ast.Starred):
            pending.append(current.value)
        else:
            yield current


@scan_cached
def walk_tree(tree: ast.AST) -> tuple[ast.AST, ...]:
    """Returns every node under `tree`, in `ast.walk` order.

    Callers share one tuple, so they read the nodes and never rewrite a tree.
    Pass a whole module tree rather than a subtree: caching subtree walks too
    measured no faster, since a subtree holds a small share of a file's nodes.
    Within a scan each whole-package rule reuses the walk of every module. It
    reads each node's `_fields` directly rather than through the per-node
    generators of `ast.walk`, which halves the time a walk takes.
    """
    nodes = [tree]
    for node in nodes:
        for name in node._fields:
            value = getattr(node, name, None)
            if isinstance(value, ast.AST):
                nodes.append(value)
            elif isinstance(value, list):
                items = cast("list[object]", value)
                nodes.extend([item for item in items if isinstance(item, ast.AST)])
    return tuple(nodes)


def is_test_class(node: ast.ClassDef) -> bool:
    """Reports whether a class is a pytest test class, collected by name."""
    return _TEST_CLASS_PATTERN.match(node.name) is not None
