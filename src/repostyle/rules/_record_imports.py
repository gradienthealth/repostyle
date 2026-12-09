"""File-wide binding counts and module-level import facts for RS079.

Counts every binding of every name across an entire module so only names bound
exactly once in the file -- by a module-level `class` statement or a
module-level import -- can resolve to a record class. Also detects aliased
imports from `typing`, `typing_extensions`, or `dataclasses`.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

_ALIASED_TYPING_MODULES = frozenset({"dataclasses", "typing", "typing_extensions"})

ModuleParts = tuple[str, ...]
SymbolTarget = tuple[str, ModuleParts]


@dataclass(frozen=True)
class ModuleImports:
    """Module-level record-class imports and file-wide binding counts."""

    symbols: dict[str, SymbolTarget]
    """Single-binding module-level first-party `from ... import` symbols."""
    modules: dict[str, ModuleParts]
    """Single-binding module-level first-party module aliases."""
    unique_names: frozenset[str]
    """Names bound at most once across the entire file."""
    has_aliased_typing_import: bool
    """Whether the file aliases any import from typing or dataclasses."""


def collect_imports(
    tree: ast.Module, relative: str, first_party_names: frozenset[str]
) -> ModuleImports:
    """Collects single-binding module-level imports and typing-alias flags."""
    counts = count_bindings(tree.body)
    unique = frozenset(name for name, count in counts.items() if count == 1)
    symbols: dict[str, SymbolTarget] = {}
    modules: dict[str, ModuleParts] = {}
    for stmt in _module_level_statements(tree):
        if isinstance(stmt, ast.ImportFrom):
            from_symbols, from_modules = _from_import_bindings(
                stmt, relative, first_party_names, unique
            )
            symbols.update(from_symbols)
            modules.update(from_modules)
        elif isinstance(stmt, ast.Import):
            modules.update(_plain_import_bindings(stmt, first_party_names, unique))
    return ModuleImports(
        symbols=symbols,
        modules=modules,
        unique_names=unique,
        has_aliased_typing_import=_has_aliased_typing_import(tree),
    )


def count_bindings(nodes: Iterable[ast.AST]) -> Counter[str]:
    """Counts every binding or scope declaration of every name in `nodes`."""
    counts: Counter[str] = Counter()
    pending: list[ast.AST] = list(nodes)
    while pending:
        node = pending.pop()
        for name in _direct_bindings(node):
            counts[name] += 1
        pending.extend(ast.iter_child_nodes(node))
    return counts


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
        if alias.name == "*":
            continue
        bound = alias.asname or alias.name
        if bound not in unique or bound not in first_party_names:
            continue
        symbols[bound] = (alias.name, mod_parts)
        modules[bound] = (*mod_parts, alias.name)
    return symbols, modules


def _has_aliased_typing_import(tree: ast.Module) -> bool:
    """Reports whether `tree` aliases any typing or dataclasses import."""
    pending: list[ast.AST] = list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in _ALIASED_TYPING_MODULES and any(
                alias.asname is not None for alias in node.names
            ):
                return True
        elif isinstance(node, ast.Import):
            if any(
                alias.asname is not None
                and alias.name.split(".")[0] in _ALIASED_TYPING_MODULES
                for alias in node.names
            ):
                return True
        else:
            pending.extend(ast.iter_child_nodes(node))
    return False


def _module_level_statements(tree: ast.Module) -> Iterator[ast.stmt]:
    """Yields top-level statements and `if TYPE_CHECKING:` statements."""
    for stmt in tree.body:
        if isinstance(stmt, ast.If) and _is_type_checking_guard(stmt):
            yield from stmt.body
        else:
            yield stmt


def _is_type_checking_guard(node: ast.If) -> bool:
    """Reports whether `node` is an `if TYPE_CHECKING:` guard."""
    test = node.test
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    return isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"


def _other_direct_bindings(node: ast.AST) -> Iterator[str]:
    """Yields names bound by imports, handlers, or match patterns."""
    if isinstance(node, ast.Import | ast.ImportFrom):
        yield from _import_alias_names(node)
    elif (isinstance(node, ast.ExceptHandler) and node.name is not None) or (
        isinstance(node, ast.MatchAs | ast.MatchStar) and node.name is not None
    ):
        yield node.name
    elif isinstance(node, ast.MatchMapping) and node.rest is not None:
        yield node.rest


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
