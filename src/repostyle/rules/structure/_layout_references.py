"""The module names each top-level definition's body reads."""

from __future__ import annotations

import ast
import symtable
from collections.abc import Iterator, Mapping

from repostyle.languages import python_symbol_table

_DefNode = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


def body_references(
    source: str, names: Mapping[str, ast.stmt]
) -> Mapping[str, frozenset[str]]:
    """Maps each top-level name to the other top-level names its body reads.

    `symtable` resolves names against their scope, so a deferred body call is
    captured while a local that shadows a module name is not. A name read only
    in the annotation of an annotated local is not a reference: CPython never
    evaluates such an annotation, and from Python 3.14 `symtable` no longer
    reports it, so dropping it makes every version agree. A constant has no
    body and maps to the empty set.

    Args:
        source: The module's text, which `parse_python` read.
        names: Each top-level binding name and the statement defining it.
    """
    children = {
        child.get_name(): child for child in python_symbol_table(source).get_children()
    }
    body: dict[str, frozenset[str]] = {}
    for name, stmt in names.items():
        refs = _collect_global_refs(children[name]) if name in children else set[str]()
        if isinstance(stmt, _DefNode):
            refs -= _annotated_local_only_names(stmt)
        body[name] = frozenset(refs & names.keys()) - {name}
    return body


def _annotated_local_only_names(node: _DefNode) -> set[str]:
    """Returns the names read only in annotated-local annotations under `node`.

    An annotated local is an annotated assignment whose nearest enclosing scope
    is a function. Any other read of a name anywhere in the body keeps it.
    """
    annotated: set[str] = set()
    other: set[str] = set()
    for child, is_annotated_local in _body_nodes(node):
        if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load):
            (annotated if is_annotated_local else other).add(child.id)
    return annotated - other


def _body_nodes(node: _DefNode) -> Iterator[tuple[ast.AST, bool]]:
    """Yields each node under the body of `node` and whether a local annotates.

    Only a function or class body holds statements, so the nearest definition
    around an annotated assignment decides whether it is a local.
    """
    is_function = not isinstance(node, ast.ClassDef)
    pending: list[tuple[ast.AST, bool, bool]] = [
        (stmt, is_function, False) for stmt in node.body
    ]
    while pending:
        current, in_function, in_annotation = pending.pop()
        yield current, in_annotation
        if isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef):
            in_function = True
        elif isinstance(current, ast.ClassDef):
            in_function = False
        for child in ast.iter_child_nodes(current):
            is_local_annotation = (
                in_function
                and isinstance(current, ast.AnnAssign)
                and child is current.annotation
            )
            pending.append((child, in_function, in_annotation or is_local_annotation))


def _collect_global_refs(table: symtable.SymbolTable) -> set[str]:
    """Returns the module globals a symbol table and its nested scopes read.

    `symtable` resolves each name against its scope, so a parameter or local
    that shadows a module name is not reported -- only true global references
    are, which keeps the dependency graph free of phantom edges. From Python
    3.14 the annotations of a class body sit in a child annotation scope that
    reports a class attribute it reads as global, so the class's own locals are
    dropped from that scope's reads, as earlier versions resolve them.
    """
    names = {symbol.get_name() for symbol in table.get_symbols() if symbol.is_global()}
    class_locals = (
        {symbol.get_name() for symbol in table.get_symbols() if symbol.is_local()}
        if table.get_type() == "class"
        else set[str]()
    )
    for child in table.get_children():
        reads = _collect_global_refs(child)
        if child.get_type() == "annotation":
            reads -= class_locals
        names |= reads
    return names
