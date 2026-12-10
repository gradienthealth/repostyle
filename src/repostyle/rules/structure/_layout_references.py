"""The module names each top-level definition's body reads."""

from __future__ import annotations

import ast
import symtable
from collections.abc import Mapping
from pathlib import Path

_DefNode = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


def body_references(
    path: Path, source: str, tree: ast.Module, names: Mapping[str, ast.stmt]
) -> Mapping[str, frozenset[str]]:
    """Maps each top-level name to the other top-level names its body reads.

    `symtable` resolves names against their scope, so a deferred body call is
    captured while a local that shadows a module name is not. Before Python
    3.14, `symtable` also reports a name read in an annotated assignment inside
    a function, unless the module imports `annotations` from `__future__`; 3.14
    moved those annotations into scopes of their own and dropped them. They are
    added back from the syntax tree, so the result is the same on every
    version. A local or parameter that shadows a module name in such an
    annotation still counts as a read of the module name. A constant has no
    body and maps to the empty set.

    Args:
        path: The file `source` came from, named in `symtable` errors.
        source: The module's text.
        tree: The parsed `source`.
        names: Each top-level binding name and the statement defining it.
    """
    children = {
        child.get_name(): child
        for child in symtable.symtable(source, str(path), "exec").get_children()
    }
    is_evaluated = not _has_future_annotations(tree)
    body: dict[str, frozenset[str]] = {}
    for name, stmt in names.items():
        refs = _collect_global_refs(children[name]) if name in children else set[str]()
        if is_evaluated and isinstance(stmt, _DefNode):
            refs |= _annotated_assignment_refs(stmt)
        body[name] = frozenset(refs & names.keys()) - {name}
    return body


def _annotated_assignment_refs(node: _DefNode) -> set[str]:
    """Returns the names read in the annotated assignments under `node`."""
    return {
        name.id
        for statement in ast.walk(node)
        if isinstance(statement, ast.AnnAssign)
        for name in ast.walk(statement.annotation)
        if isinstance(name, ast.Name)
    }


def _collect_global_refs(table: symtable.SymbolTable) -> set[str]:
    """Returns the module globals a symbol table and its nested scopes read.

    `symtable` resolves each name against its scope, so a parameter or local
    that shadows a module name is not reported -- only true global references
    are, which keeps the dependency graph free of phantom edges.
    """
    names = {symbol.get_name() for symbol in table.get_symbols() if symbol.is_global()}
    for child in table.get_children():
        names |= _collect_global_refs(child)
    return names


def _has_future_annotations(tree: ast.Module) -> bool:
    """Reports whether the module imports `annotations` from `__future__`."""
    return any(
        isinstance(stmt, ast.ImportFrom)
        and stmt.module == "__future__"
        and any(alias.name == "annotations" for alias in stmt.names)
        for stmt in tree.body
    )
