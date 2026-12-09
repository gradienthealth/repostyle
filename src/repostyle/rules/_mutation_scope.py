"""Scope, rebinding, and mutable-collection analysis for RS078.

Collects each function's parameters, plain local rebindings, and which bindings
denote builtin mutable collections (`list`, `dict`, `set`, `bytearray`,
`collections` mutable containers, and `MutableMapping`/`MutableSequence`/
`MutableSet`).
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

_COMP_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_MUTABLE_CONSTRUCTOR_NAMES = frozenset(
    {
        "Counter", "OrderedDict", "bytearray", "defaultdict",
        "deque", "dict", "list", "set",
    }
)
_MUTABLE_ANNOTATION_NAMES = _MUTABLE_CONSTRUCTOR_NAMES | frozenset(
    {
        "DefaultDict", "Deque", "Dict", "List", "Set",
        "MutableMapping", "MutableSequence", "MutableSet",
    }
)
_MUTABLE_FACTORY_METHODS = frozenset({"fromhex", "fromkeys"})
_MUTABLE_LITERALS = (
    ast.List, ast.ListComp, ast.Dict, ast.DictComp, ast.Set, ast.SetComp
)
_MUTABLE_MODULES = frozenset(
    {"abc", "builtins", "collections", "typing", "typing_extensions"}
)
_NESTED_SCOPE_NODES = (
    ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda
)
_UNION_WRAPPERS = frozenset({"Optional", "Union"})

RECEIVER_NAMES = frozenset({"self", "cls", "mcs"})

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
OwnNode = tuple[ast.AST, frozenset[str]]


@dataclass(frozen=True)
class ScopeBindings:
    """Local names bound directly in one enclosing function."""

    names: frozenset[str]
    """Parameter and local names bound in the function, excluding receivers."""
    mutable_collections: frozenset[str]
    """Subset of `names` annotated or bound as a builtin mutable collection."""


def function_scope(function: FunctionNode) -> ScopeBindings:
    """Collects the bindings `function` exposes to nested functions."""
    params = parameter_bindings(function)
    locals_bound = plain_rebindings(function)
    mutable_locals = frozenset(
        name
        for node, _ in iter_own_nodes(function.body, frozenset())
        for name in _local_mutable_names(node)
    )
    return ScopeBindings(
        names=(params.names | locals_bound) - RECEIVER_NAMES,
        mutable_collections=(params.mutable_collections | mutable_locals)
        - RECEIVER_NAMES,
    )


def iter_own_nodes(
    nodes: Iterable[ast.AST], shadowed: frozenset[str]
) -> Iterator[OwnNode]:
    """Yields nodes in a function body without entering nested scopes."""
    for node in nodes:
        if isinstance(node, _NESTED_SCOPE_NODES):
            continue
        yield node, shadowed
        if isinstance(node, _COMP_NODES):
            yield from _iter_comprehension_nodes(node, shadowed)
        else:
            yield from iter_own_nodes(ast.iter_child_nodes(node), shadowed)


def parameter_bindings(function: FunctionNode) -> ScopeBindings:
    """Returns parameter bindings for `function`, excluding receivers."""
    arguments = function.args
    declared = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
    params = frozenset(
        arg.arg for arg in declared if arg.arg not in RECEIVER_NAMES
    )
    mutable = frozenset(
        arg.arg
        for arg in declared
        if arg.arg not in RECEIVER_NAMES and _is_mutable_annotation(arg.annotation)
    )
    return ScopeBindings(names=params, mutable_collections=mutable)


def plain_rebindings(function: FunctionNode) -> frozenset[str]:
    """Returns names rebound by plain assignment or def in `function`."""
    rebound: set[str] = set()
    pending: list[ast.AST] = list(function.body)
    while pending:
        node = pending.pop()
        if isinstance(node, (*_FUNCTION_NODES, ast.ClassDef)):
            rebound.add(node.name)
            continue
        if isinstance(node, ast.Lambda):
            continue
        rebound.update(_statement_rebindings(node))
        if isinstance(node, _COMP_NODES):
            pending.extend(_walrus_nodes(node))
        else:
            pending.extend(ast.iter_child_nodes(node))
    return frozenset(rebound)


def _iter_comprehension_nodes(
    node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
    shadowed: frozenset[str],
) -> Iterator[OwnNode]:
    """Yields comprehension nodes while tracking shadowed loop targets."""
    inner_shadowed = shadowed
    for generator in node.generators:
        yield from iter_own_nodes((generator.iter,), inner_shadowed)
        inner_shadowed = inner_shadowed | frozenset(
            _bare_target_names(generator.target)
        )
        yield from iter_own_nodes(generator.ifs, inner_shadowed)
    if isinstance(node, ast.DictComp):
        yield from iter_own_nodes((node.key, node.value), inner_shadowed)
    else:
        yield from iter_own_nodes((node.elt,), inner_shadowed)


def _local_mutable_names(node: ast.AST) -> Iterator[str]:
    """Yields local names bound to a builtin mutable collection at `node`."""
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        if _is_mutable_annotation(node.annotation) or (
            node.value is not None and _is_mutable_value(node.value)
        ):
            yield node.target.id
    elif isinstance(node, ast.Assign):
        for target in node.targets:
            yield from _mutable_assigned_names(target, node.value)
    elif isinstance(node, ast.NamedExpr) and _is_mutable_value(node.value):
        yield node.target.id


def _is_mutable_annotation(annotation: ast.expr | None) -> bool:
    """Reports whether `annotation` names a builtin mutable collection."""
    if annotation is None:
        return False
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        try:
            parsed = ast.parse(annotation.value, mode="eval")
        except SyntaxError:
            return False
        return _is_mutable_annotation(parsed.body)
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        return _is_mutable_annotation(annotation.left) or _is_mutable_annotation(
            annotation.right
        )
    if isinstance(annotation, ast.Subscript):
        return _is_mutable_subscript(annotation)
    return _is_mutable_type_ref(annotation)


def _is_mutable_subscript(annotation: ast.Subscript) -> bool:
    """Reports whether a subscripted annotation is a mutable collection."""
    wrapper = _simple_name(annotation.value)
    if wrapper in _UNION_WRAPPERS:
        if isinstance(annotation.slice, ast.Tuple):
            return any(_is_mutable_annotation(elt) for elt in annotation.slice.elts)
        return _is_mutable_annotation(annotation.slice)
    if wrapper == "Annotated" and isinstance(annotation.slice, ast.Tuple):
        return bool(annotation.slice.elts) and _is_mutable_annotation(
            annotation.slice.elts[0]
        )
    return _is_mutable_type_ref(annotation.value)


def _is_mutable_type_ref(node: ast.expr) -> bool:
    """Reports whether a type reference names a mutable collection."""
    if isinstance(node, ast.Name):
        return node.id in _MUTABLE_ANNOTATION_NAMES
    if isinstance(node, ast.Attribute):
        return (
            node.attr in _MUTABLE_ANNOTATION_NAMES
            and _root_name(node) in _MUTABLE_MODULES
        )
    return False


def _mutable_assigned_names(target: ast.expr, value: ast.expr) -> Iterator[str]:
    """Yields names in `target` bound to a mutable collection expression."""
    if isinstance(target, ast.Name) and _is_mutable_value(value):
        yield target.id
    elif isinstance(target, ast.Tuple | ast.List) and isinstance(
        value, ast.Tuple | ast.List
    ):
        if len(target.elts) == len(value.elts):
            for subtarget, subvalue in zip(target.elts, value.elts, strict=True):
                yield from _mutable_assigned_names(subtarget, subvalue)


def _is_mutable_value(value: ast.expr) -> bool:
    """Reports whether `value` constructs a builtin mutable collection."""
    if isinstance(value, _MUTABLE_LITERALS):
        return True
    if not isinstance(value, ast.Call):
        return False
    func = value.func
    if isinstance(func, ast.Name):
        return func.id in _MUTABLE_CONSTRUCTOR_NAMES
    if isinstance(func, ast.Attribute):
        if (
            func.attr in _MUTABLE_CONSTRUCTOR_NAMES
            and _root_name(func) in _MUTABLE_MODULES
        ):
            return True
        if (
            isinstance(func.value, ast.Name)
            and func.value.id in _MUTABLE_CONSTRUCTOR_NAMES
            and func.attr in _MUTABLE_FACTORY_METHODS
        ):
            return True
    return False


def _statement_rebindings(node: ast.AST) -> Iterator[str]:
    """Yields bare names rebound directly by one statement or pattern node."""
    for target in _rebind_targets(node):
        yield from _bare_target_names(target)
    yield from _other_rebindings(node)


def _bare_target_names(target: ast.expr) -> Iterator[str]:
    """Yields bare `Name` identifiers directly bound by `target`."""
    for leaf in unpack_target(target):
        if isinstance(leaf, ast.Name):
            yield leaf.id


def unpack_target(target: ast.expr) -> Iterator[ast.expr]:
    """Unpacks tuple, list, and starred assignment targets to leaf nodes."""
    if isinstance(target, ast.Tuple | ast.List):
        for element in target.elts:
            yield from unpack_target(element)
    elif isinstance(target, ast.Starred):
        yield from unpack_target(target.value)
    else:
        yield target


def _other_rebindings(node: ast.AST) -> Iterator[str]:
    """Yields names bound by handlers, imports, or match patterns."""
    if isinstance(node, ast.ExceptHandler) and node.name is not None:
        yield node.name
    elif isinstance(node, ast.Import | ast.ImportFrom):
        for alias in node.names:
            yield (alias.asname or alias.name).split(".")[0]
    elif isinstance(node, ast.MatchAs | ast.MatchStar) and node.name is not None:
        yield node.name
    elif isinstance(node, ast.MatchMapping) and node.rest is not None:
        yield node.rest


def _rebind_targets(node: ast.AST) -> Sequence[ast.expr]:
    """Returns target expressions directly bound by `node`."""
    if isinstance(node, ast.Assign):
        return node.targets
    if isinstance(node, ast.AnnAssign) and node.value is not None:
        return (node.target,)
    if isinstance(node, ast.NamedExpr | ast.For | ast.AsyncFor):
        return (node.target,)
    if isinstance(node, ast.With | ast.AsyncWith):
        return tuple(
            item.optional_vars for item in node.items if item.optional_vars is not None
        )
    return ()


def _root_name(node: ast.Attribute) -> str | None:
    """Returns the leftmost `Name` identifier of a dotted attribute chain."""
    current: ast.expr = node.value
    while isinstance(current, ast.Attribute):
        current = current.value
    return current.id if isinstance(current, ast.Name) else None


def _simple_name(node: ast.expr) -> str | None:
    """Returns the final identifier of a `Name` or `Attribute` expression."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _walrus_nodes(node: ast.AST) -> Iterator[ast.NamedExpr]:
    """Yields walrus expressions in a comprehension outside nested scopes."""
    pending = list(ast.iter_child_nodes(node))
    while pending:
        current = pending.pop()
        if isinstance(current, _NESTED_SCOPE_NODES):
            continue
        if isinstance(current, ast.NamedExpr):
            yield current
        pending.extend(ast.iter_child_nodes(current))
