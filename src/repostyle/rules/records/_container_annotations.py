"""Verified stdlib import and outer-container annotation helpers for RS080.

Resolves builtin and stdlib mutable container types (`list`, `dict`, `set`,
`bytearray`, `collections` mutable containers, and `typing` / `collections.abc`
mutable generics) conservatively: bare builtins count only when unbound at
module level or in any scope enclosing the annotation, and
`collections`/`typing`/`dataclasses` names count only through verified
module-level imports (with aliases resolved) in a file without `import *`. All
annotation inspection uses explicit stacks so deeply nested types never hit
Python's recursion limit.
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import NamedTuple

from repostyle._ast_helpers import parse_annotation_string
from repostyle.rules.records._container_scopes import verified_override_symbols
from repostyle.rules.records._record_annotations import dotted_parts
from repostyle.rules.records._record_imports import (
    ModuleImports,
    ModuleParts,
    module_level_statements,
)

_StdlibSymbol = tuple[ModuleParts, str]

_BUILTIN_NAMES = frozenset({"bytearray", "dict", "list", "object", "set"})
_DATACLASS_SYMBOL: _StdlibSymbol = (("dataclasses",), "dataclass")
_STDLIB_ROOTS = frozenset(
    {"builtins", "collections", "dataclasses", "typing", "typing_extensions"}
)
_TYPING_MODULE_PARTS: tuple[ModuleParts, ...] = (("typing",), ("typing_extensions",))

_ANNOTATED_SYMBOLS = frozenset((mod, "Annotated") for mod in _TYPING_MODULE_PARTS)
_IGNORED_BASE_SYMBOLS = frozenset(
    {
        (("builtins",), "object"),
        *(
            (mod, name)
            for mod in _TYPING_MODULE_PARTS
            for name in ("Generic", "Protocol")
        ),
    }
)
_OPTIONAL_SYMBOLS = frozenset((mod, "Optional") for mod in _TYPING_MODULE_PARTS)
_OVERRIDE_SYMBOLS = frozenset((mod, "override") for mod in _TYPING_MODULE_PARTS)
_UNION_SYMBOLS = frozenset((mod, "Union") for mod in _TYPING_MODULE_PARTS)

_SEQ_SUGGESTION = "'tuple' or 'Sequence'"
_MAP_SUGGESTION = "'Mapping'"
_SET_SUGGESTION = "'frozenset' or 'AbstractSet'"
_BYTES_SUGGESTION = "'bytes'"


class MutableContainer(NamedTuple):
    """A matched mutable container paired with its read-only suggestion."""

    name: str
    """Canonical container type name for diagnostics."""
    replacement: str
    """Suggested read-only annotation spelling."""


_MUTABLE_SYMBOLS: dict[_StdlibSymbol, MutableContainer] = {
    (("builtins",), "list"): MutableContainer("list", _SEQ_SUGGESTION),
    (("builtins",), "dict"): MutableContainer("dict", _MAP_SUGGESTION),
    (("builtins",), "set"): MutableContainer("set", _SET_SUGGESTION),
    (("builtins",), "bytearray"): MutableContainer("bytearray", _BYTES_SUGGESTION),
    (("collections",), "deque"): MutableContainer("deque", _SEQ_SUGGESTION),
    (("collections",), "defaultdict"): MutableContainer("defaultdict", _MAP_SUGGESTION),
    (("collections",), "OrderedDict"): MutableContainer("OrderedDict", _MAP_SUGGESTION),
    (("collections",), "Counter"): MutableContainer("Counter", _MAP_SUGGESTION),
    (("collections", "abc"), "MutableMapping"): MutableContainer(
        "MutableMapping", _MAP_SUGGESTION
    ),
    (("collections", "abc"), "MutableSequence"): MutableContainer(
        "MutableSequence", _SEQ_SUGGESTION
    ),
    (("collections", "abc"), "MutableSet"): MutableContainer(
        "MutableSet", _SET_SUGGESTION
    ),
    **{
        (mod, name): MutableContainer(name, suggestion)
        for mod in _TYPING_MODULE_PARTS
        for name, suggestion in (
            ("List", _SEQ_SUGGESTION),
            ("Dict", _MAP_SUGGESTION),
            ("Set", _SET_SUGGESTION),
            ("DefaultDict", _MAP_SUGGESTION),
            ("OrderedDict", _MAP_SUGGESTION),
            ("Counter", _MAP_SUGGESTION),
            ("Deque", _SEQ_SUGGESTION),
            ("MutableMapping", _MAP_SUGGESTION),
            ("MutableSequence", _SEQ_SUGGESTION),
            ("MutableSet", _SET_SUGGESTION),
        )
    },
}


@dataclass(frozen=True)
class StdlibImports:
    """Verified module-level stdlib imports and module-level bindings."""

    symbols: Mapping[str, _StdlibSymbol]
    """Verified `from ... import` stdlib symbols, aliases resolved."""
    modules: Mapping[str, ModuleParts]
    """Single-binding stdlib module imports and aliases."""
    module_bound_names: frozenset[str]
    """Names bound directly at module level."""
    has_star_import: bool
    """Whether the module contains any `from ... import *` statement."""


def collect_stdlib_imports(
    tree: ast.Module, imported: ModuleImports, module_bound: frozenset[str]
) -> StdlibImports:
    """Collects verified module-level stdlib imports from `tree`."""
    if imported.has_star_import:
        return StdlibImports(
            symbols={},
            modules={},
            module_bound_names=module_bound,
            has_star_import=True,
        )
    symbols: dict[str, _StdlibSymbol] = {}
    modules: dict[str, ModuleParts] = {}
    unique = imported.unique_names
    for stmt in module_level_statements(tree):
        if isinstance(stmt, ast.Import):
            modules.update(_stdlib_import_modules(stmt, unique))
        elif isinstance(stmt, ast.ImportFrom):
            from_symbols, from_modules = _stdlib_from_bindings(stmt, unique)
            symbols.update(from_symbols)
            modules.update(from_modules)
    symbols.update(verified_override_symbols(tree))
    return StdlibImports(
        symbols=symbols,
        modules=modules,
        module_bound_names=module_bound,
        has_star_import=False,
    )


def is_frozen_dataclass(node: ast.ClassDef, imports: StdlibImports) -> bool:
    """Reports whether `node` carries `@dataclasses.dataclass(frozen=True)`."""
    return any(
        isinstance(decorator, ast.Call)
        and _resolve_stdlib_symbol(decorator.func, imports, imports.module_bound_names)
        == _DATACLASS_SYMBOL
        and _has_literal_frozen_true(decorator)
        for decorator in node.decorator_list
    )


def is_ignored_class_base(
    base: ast.expr, imports: StdlibImports, shadowed: frozenset[str]
) -> bool:
    """Reports whether `base` is `object` or verified `Generic`/`Protocol`.

    Args:
        shadowed: Names bound by the class's own type parameters; module-level
            bindings are added from `imports`.
    """
    target = base.value if isinstance(base, ast.Subscript) else base
    scope_shadowed = imports.module_bound_names | shadowed
    return (
        _resolve_stdlib_symbol(target, imports, scope_shadowed) in _IGNORED_BASE_SYMBOLS
    )


def is_override_method(
    node: ast.FunctionDef | ast.AsyncFunctionDef, imports: StdlibImports
) -> bool:
    """Reports whether `node` has a verified `typing.override` decorator."""
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if (
            _resolve_stdlib_symbol(target, imports, imports.module_bound_names)
            in _OVERRIDE_SYMBOLS
        ):
            return True
    return False


def outer_mutable_container(
    annotation: ast.expr | None,
    imports: StdlibImports,
    shadowed: frozenset[str],
) -> MutableContainer | None:
    """Returns the first outer mutable container in `annotation`, if any.

    Unwraps string annotations, PEP 604 unions (`X | Y`), and verified
    `Optional`, `Union`, and `Annotated` wrappers iteratively. Never descends
    into other subscript arguments, so nested generics like `tuple[list[int],
    ...]` and dataclass markers like `ClassVar[list[int]]` or
    `InitVar[list[int]]` return `None`.

    Args:
        shadowed: Every name bound in the annotation's scope, module-level
            bindings included.
    """
    if annotation is None:
        return None
    pending: list[ast.expr] = [annotation]
    while pending:
        match, children = _annotation_step(pending.pop(), imports, shadowed)
        if match is not None:
            return match
        pending.extend(children)
    return None


def _annotation_step(
    node: ast.expr, imports: StdlibImports, shadowed: frozenset[str]
) -> tuple[MutableContainer | None, tuple[ast.expr, ...]]:
    """Inspects one annotation node, returning `(match, children_to_visit)`."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        parsed = parse_annotation_string(node.value)
        return None, () if parsed is None else (parsed,)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return None, (node.right, node.left)
    if isinstance(node, ast.Subscript):
        return _inspect_subscript(node, imports, shadowed)
    return _mutable_ref(node, imports, shadowed), ()


def _has_literal_frozen_true(call: ast.Call) -> bool:
    """Reports whether `call` passes literal `frozen=True`."""
    return any(
        keyword.arg == "frozen"
        and isinstance(keyword.value, ast.Constant)
        and keyword.value.value is True
        for keyword in call.keywords
    )


def _inspect_subscript(
    node: ast.Subscript, imports: StdlibImports, shadowed: frozenset[str]
) -> tuple[MutableContainer | None, tuple[ast.expr, ...]]:
    """Unwraps verified union/`Annotated` wrappers or checks `node.value`."""
    wrapper = _resolve_stdlib_symbol(node.value, imports, shadowed)
    unwrapper = None if wrapper is None else _WRAPPER_UNWRAPPERS.get(wrapper)
    if unwrapper is not None:
        return None, unwrapper(node.slice)
    return _mutable_ref(node.value, imports, shadowed), ()


def _mutable_ref(
    node: ast.expr, imports: StdlibImports, shadowed: frozenset[str]
) -> MutableContainer | None:
    """Returns the `MutableContainer` named by `node`, or `None`."""
    symbol = _resolve_stdlib_symbol(node, imports, shadowed)
    return None if symbol is None else _MUTABLE_SYMBOLS.get(symbol)


def _resolve_stdlib_symbol(
    expr: ast.expr, imports: StdlibImports, shadowed: frozenset[str]
) -> _StdlibSymbol | None:
    """Resolves a name or dotted expression to a verified stdlib symbol."""
    if isinstance(expr, ast.Name):
        return _resolve_stdlib_name(expr.id, imports, shadowed)
    if isinstance(expr, ast.Attribute):
        parts = dotted_parts(expr)
        if len(parts) >= 2 and (base := imports.modules.get(parts[0])) is not None:
            return base + parts[1:-1], parts[-1]
    return None


def _resolve_stdlib_name(
    name: str, imports: StdlibImports, shadowed: frozenset[str]
) -> _StdlibSymbol | None:
    """Resolves a bare name to a verified import or unshadowed builtin."""
    if name in imports.symbols:
        return imports.symbols[name]
    if name in _BUILTIN_NAMES and name not in shadowed:
        return (("builtins",), name)
    return None


def _stdlib_from_bindings(
    stmt: ast.ImportFrom, unique: frozenset[str]
) -> tuple[dict[str, _StdlibSymbol], dict[str, ModuleParts]]:
    """Returns single-binding stdlib symbols and `collections.abc` aliases."""
    symbols: dict[str, _StdlibSymbol] = {}
    modules: dict[str, ModuleParts] = {}
    if stmt.level != 0 or not stmt.module:
        return symbols, modules
    mod_parts = tuple(stmt.module.split("."))
    if mod_parts[0] not in _STDLIB_ROOTS:
        return symbols, modules
    for alias in stmt.names:
        if alias.name == "*":
            continue
        bound = alias.asname or alias.name
        if bound not in unique:
            continue
        if mod_parts == ("collections",) and alias.name == "abc":
            modules[bound] = ("collections", "abc")
        else:
            symbols[bound] = (mod_parts, alias.name)
    return symbols, modules


def _stdlib_import_modules(
    stmt: ast.Import, unique: frozenset[str]
) -> Iterator[tuple[str, ModuleParts]]:
    """Yields `(bound, module_parts)` for single-binding stdlib imports."""
    for alias in stmt.names:
        parts = tuple(alias.name.split("."))
        if parts[0] not in _STDLIB_ROOTS:
            continue
        bound = alias.asname or parts[0]
        if bound not in unique:
            continue
        yield bound, parts if alias.asname else (parts[0],)


def _unwrap_annotated(slice_node: ast.expr) -> tuple[ast.expr, ...]:
    """Unwraps the underlying type of `Annotated[T, ...]`."""
    if isinstance(slice_node, ast.Tuple) and slice_node.elts:
        return (slice_node.elts[0],)
    return ()


def _unwrap_optional(slice_node: ast.expr) -> tuple[ast.expr, ...]:
    """Unwraps the inner type of `Optional[T]`."""
    return () if isinstance(slice_node, ast.Tuple) else (slice_node,)


def _unwrap_union(slice_node: ast.expr) -> tuple[ast.expr, ...]:
    """Unwraps `Union[A, B, ...]` in reverse order for stack traversal."""
    if isinstance(slice_node, ast.Tuple):
        return tuple(reversed(slice_node.elts))
    return (slice_node,)


_SliceUnwrapper = Callable[[ast.expr], tuple[ast.expr, ...]]

_WRAPPER_UNWRAPPERS: dict[_StdlibSymbol, _SliceUnwrapper] = {
    **dict.fromkeys(_OPTIONAL_SYMBOLS, _unwrap_optional),
    **dict.fromkeys(_UNION_SYMBOLS, _unwrap_union),
    **dict.fromkeys(_ANNOTATED_SYMBOLS, _unwrap_annotated),
}
