"""File-wide binding counts and module-level import facts for RS079.

Counts every binding of every name across an entire module so only names bound
once in the file -- by a module-level `class` statement or a module-level
import -- can resolve to a record class. Also detects star imports, aliased
typing/dataclasses imports, stdlib `dataclass`/`Generic`/`Protocol` imports,
and assignment-bound names.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

_ALIASED_TYPING_MODULES = frozenset({"dataclasses", "typing", "typing_extensions"})
_TYPING_IGNORED_BASES = frozenset({"Generic", "Protocol"})
_TYPING_MODULES = frozenset({"typing", "typing_extensions"})
_TYPE_ALIAS_NODE = getattr(ast, "TypeAlias", None)
_TYPE_PARAM_NODES = tuple(
    cls
    for name in ("TypeVar", "ParamSpec", "TypeVarTuple")
    if (cls := getattr(ast, name, None)) is not None
)

ModuleParts = tuple[str, ...]
SymbolTarget = tuple[str, ModuleParts]


@dataclass(frozen=True)
class ModuleImports:
    """Module-level record-class imports and file-wide binding facts."""

    symbols: Mapping[str, SymbolTarget]
    """Single-binding module-level first-party `from ... import` symbols."""
    modules: Mapping[str, ModuleParts]
    """Single-binding module-level first-party module aliases."""
    unique_names: frozenset[str]
    """Names bound once in the file, or empty if the file uses `import *`."""
    bound_names: frozenset[str]
    """Every name bound anywhere in the file."""
    assigned_names: frozenset[str]
    """Names bound by any assignment or type alias anywhere in the file."""
    has_aliased_typing_import: bool
    """Whether the file aliases any import from typing or dataclasses."""
    has_star_import: bool
    """Whether the file contains any `from ... import *` statement."""
    has_dataclass_symbol: bool
    """Whether `dataclass` uniquely imports `dataclasses.dataclass`."""
    has_dataclasses_module: bool
    """Whether `dataclasses` uniquely imports the `dataclasses` module."""
    typing_ignored_bases: frozenset[str]
    """Subset of `Generic`/`Protocol` uniquely imported from typing."""
    typing_modules: frozenset[str]
    """Subset of `typing`/`typing_extensions` uniquely imported as modules."""


def collect_imports(
    tree: ast.Module, relative: str, first_party_names: frozenset[str]
) -> ModuleImports:
    """Collects single-binding module-level imports and typing-safety flags."""
    counts = count_bindings(tree.body)
    has_star, has_aliased, assigned = _scan_module_flags(tree)
    unique = (
        frozenset()
        if has_star
        else frozenset(name for name, count in counts.items() if count == 1)
    )
    symbols: dict[str, SymbolTarget] = {}
    modules: dict[str, ModuleParts] = {}
    has_dc_symbol = False
    has_dc_module = False
    ignored_bases: set[str] = set()
    typing_mods: set[str] = set()
    for stmt in module_level_statements(tree):
        if isinstance(stmt, ast.ImportFrom):
            from_symbols, from_modules = _from_import_bindings(
                stmt, relative, first_party_names, unique
            )
            symbols.update(from_symbols)
            modules.update(from_modules)
            has_dc_symbol, ignored_bases = _record_stdlib_from(
                stmt, unique, has_dc_symbol=has_dc_symbol, ignored_bases=ignored_bases
            )
        elif isinstance(stmt, ast.Import):
            modules.update(_plain_import_bindings(stmt, first_party_names, unique))
            has_dc_module, typing_mods = _record_stdlib_import(
                stmt, unique, has_dc_module=has_dc_module, typing_mods=typing_mods
            )
    return ModuleImports(
        symbols=symbols,
        modules=modules,
        unique_names=unique,
        bound_names=frozenset(counts),
        assigned_names=assigned,
        has_aliased_typing_import=has_aliased,
        has_star_import=has_star,
        has_dataclass_symbol=has_dc_symbol,
        has_dataclasses_module=has_dc_module,
        typing_ignored_bases=frozenset(ignored_bases),
        typing_modules=frozenset(typing_mods),
    )


def count_bindings(nodes: Iterable[ast.AST]) -> Mapping[str, int]:
    """Counts every binding or scope declaration of every name in `nodes`."""
    counts: Counter[str] = Counter()
    pending: list[ast.AST] = list(nodes)
    while pending:
        node = pending.pop()
        for name in _direct_bindings(node):
            counts[name] += 1
        pending.extend(ast.iter_child_nodes(node))
    return counts


def module_level_statements(tree: ast.Module) -> Iterator[ast.stmt]:
    """Yields top-level statements and `if TYPE_CHECKING:` statements."""
    for stmt in tree.body:
        if isinstance(stmt, ast.If) and _is_type_checking_guard(stmt):
            yield from stmt.body
        else:
            yield stmt


def module_parts(relative: str) -> ModuleParts:
    """Splits a config-relative module path into package/module name parts."""
    parts = Path(relative).with_suffix("").parts
    return parts[:-1] if parts and parts[-1] == "__init__" else parts


def _direct_bindings(node: ast.AST) -> Iterator[str]:
    """Yields names bound or declared `global`/`nonlocal` at `node`."""
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
        yield node.id
    elif isinstance(node, ast.arg):
        yield node.arg
    elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        yield node.name
    elif isinstance(node, ast.Global | ast.Nonlocal):
        yield from node.names
    else:
        yield from _other_direct_bindings(node)


def _from_import_bindings(
    stmt: ast.ImportFrom,
    relative: str,
    first_party_names: frozenset[str],
    unique: frozenset[str],
) -> tuple[dict[str, SymbolTarget], dict[str, ModuleParts]]:
    """Returns single-binding first-party entries from an `ImportFrom`."""
    mod_parts = _resolved_from_parts(stmt, relative)
    symbols: dict[str, SymbolTarget] = {}
    modules: dict[str, ModuleParts] = {}
    for alias in stmt.names:
        bound = alias.asname or alias.name
        if alias.name == "*" or bound not in unique or bound not in first_party_names:
            continue
        symbols[bound] = (alias.name, mod_parts)
        modules[bound] = (*mod_parts, alias.name)
    return symbols, modules


def _is_type_checking_guard(node: ast.If) -> bool:
    """Reports whether `node` is an `if TYPE_CHECKING:` guard."""
    test = node.test
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    return isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"


def _other_direct_bindings(node: ast.AST) -> Iterator[str]:
    """Yields names bound by imports, handlers, patterns, or type params."""
    if isinstance(node, ast.Import | ast.ImportFrom):
        yield from _import_alias_names(node)
    elif (isinstance(node, ast.ExceptHandler) and node.name is not None) or (
        isinstance(node, ast.MatchAs | ast.MatchStar) and node.name is not None
    ):
        yield node.name
    elif isinstance(node, ast.MatchMapping) and node.rest is not None:
        yield node.rest
    elif _TYPE_PARAM_NODES and isinstance(node, _TYPE_PARAM_NODES):
        yield node.name


def _import_alias_names(node: ast.Import | ast.ImportFrom) -> Iterator[str]:
    """Yields the local names bound by an `import` or `from ... import`."""
    if isinstance(node, ast.Import):
        for alias in node.names:
            yield (alias.asname or alias.name).split(".")[0]
        return
    for alias in node.names:
        if alias.name != "*":
            yield alias.asname or alias.name


def _plain_import_bindings(
    stmt: ast.Import,
    first_party_names: frozenset[str],
    unique: frozenset[str],
) -> dict[str, ModuleParts]:
    """Returns single-binding first-party entries from an `Import`."""
    modules: dict[str, ModuleParts] = {}
    for alias in stmt.names:
        parts = tuple(alias.name.split("."))
        bound = alias.asname or parts[0]
        if bound in unique and bound in first_party_names:
            modules[bound] = parts if alias.asname else (parts[0],)
    return modules


def _record_stdlib_from(
    stmt: ast.ImportFrom,
    unique: frozenset[str],
    *,
    has_dc_symbol: bool,
    ignored_bases: set[str],
) -> tuple[bool, set[str]]:
    """Updates stdlib `from` flags for one module-level `ImportFrom`."""
    if stmt.level != 0:
        return has_dc_symbol, ignored_bases
    names = {alias.name for alias in stmt.names if alias.asname is None}
    if stmt.module == "dataclasses" and "dataclass" in names and "dataclass" in unique:
        has_dc_symbol = True
    if stmt.module in _TYPING_MODULES:
        ignored_bases = ignored_bases | (names & _TYPING_IGNORED_BASES & unique)
    return has_dc_symbol, ignored_bases


def _record_stdlib_import(
    stmt: ast.Import,
    unique: frozenset[str],
    *,
    has_dc_module: bool,
    typing_mods: set[str],
) -> tuple[bool, set[str]]:
    """Updates stdlib module flags for one module-level `Import`."""
    names = {alias.name for alias in stmt.names if alias.asname is None}
    if "dataclasses" in names and "dataclasses" in unique:
        has_dc_module = True
    typing_mods = typing_mods | (names & _TYPING_MODULES & unique)
    return has_dc_module, typing_mods


def _resolved_from_parts(node: ast.ImportFrom, relative: str) -> ModuleParts:
    """Resolves a relative or absolute `from ... import` module to parts."""
    module_parts = tuple(node.module.split(".")) if node.module else ()
    if node.level == 0:
        return module_parts
    parent_parts = Path(relative).parent.parts
    trim = node.level - 1
    if trim > len(parent_parts):
        return module_parts
    base = parent_parts[: len(parent_parts) - trim] if trim else parent_parts
    return (*base, *module_parts)


def _scan_module_flags(tree: ast.Module) -> tuple[bool, bool, frozenset[str]]:
    """Scans `tree` for star imports, aliased typing imports, and assigns."""
    has_star = False
    has_aliased = False
    assigned: set[str] = set()
    pending: list[ast.AST] = list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, ast.ImportFrom):
            has_star = has_star or any(alias.name == "*" for alias in node.names)
            root = (node.module or "").split(".")[0]
            if node.level == 0 and root in _ALIASED_TYPING_MODULES:
                has_aliased = has_aliased or any(
                    alias.asname is not None for alias in node.names
                )
        elif isinstance(node, ast.Import):
            has_aliased = has_aliased or any(
                alias.asname is not None
                and alias.name.split(".")[0] in _ALIASED_TYPING_MODULES
                for alias in node.names
            )
        else:
            assigned.update(_assignment_targets(node))
            pending.extend(ast.iter_child_nodes(node))
    return has_star, has_aliased, frozenset(assigned)


def _assignment_targets(node: ast.AST) -> Iterator[str]:
    """Yields bare target names bound by an assignment or type-alias node."""
    if isinstance(node, ast.Assign):
        for target in node.targets:
            yield from _target_names(target)
    elif isinstance(node, ast.AnnAssign) and node.value is not None:
        yield from _target_names(node.target)
    elif isinstance(node, ast.AugAssign | ast.NamedExpr) and isinstance(
        node.target, ast.Name
    ):
        yield node.target.id
    elif (
        _TYPE_ALIAS_NODE is not None
        and isinstance(node, _TYPE_ALIAS_NODE)
        and isinstance(node.name, ast.Name)
    ):
        yield node.name.id


def _target_names(target: ast.expr) -> Iterator[str]:
    """Yields bare `Name` identifiers unpacked from an assignment target."""
    pending: list[ast.expr] = [target]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.Name):
            yield current.id
        elif isinstance(current, ast.Tuple | ast.List):
            pending.extend(current.elts)
        elif isinstance(current, ast.Starred):
            pending.append(current.value)
