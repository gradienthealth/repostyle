"""The module names each top-level definition's body reads."""

from __future__ import annotations

import ast
import symtable
from collections.abc import Iterator, Mapping

from repostyle.languages import python_symbol_table

_DefNode = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef

_SCOPE_TYPES = frozenset({"function", "class"})


def body_references(
    source: str, tree: ast.Module, names: Mapping[str, ast.stmt]
) -> Mapping[str, frozenset[str]]:
    """Maps each top-level name to the other top-level names its body reads.

    `symtable` resolves names against their scope, so a deferred body call is
    captured while a local that shadows a module name is not. Before Python
    3.14, `symtable` also reports a name read in an annotated assignment inside
    a function, unless the module imports `annotations` from `__future__`; 3.14
    moved those annotations into scopes of their own and dropped them. They are
    added back from the syntax tree and resolved against the scopes around
    them, so the result is the same on every version. A constant has no body
    and maps to the empty set.

    Args:
        source: The module's text, which `parse_python` read.
        tree: The parsed `source`.
        names: Each top-level binding name and the statement defining it.
    """
    module = python_symbol_table(source)
    children = {child.get_name(): child for child in module.get_children()}
    is_evaluated = not _has_future_annotations(tree)
    body: dict[str, frozenset[str]] = {}
    for name, stmt in names.items():
        refs = _collect_global_refs(children[name]) if name in children else set[str]()
        if is_evaluated and isinstance(stmt, _DefNode):
            table = _scope_table(module, stmt)
            if table is not None:
                refs |= _annotated_assignment_refs(stmt, table, ())
        body[name] = frozenset(refs & names.keys()) - {name}
    return body


def _annotated_assignment_refs(
    node: _DefNode, table: symtable.SymbolTable, outer: tuple[symtable.SymbolTable, ...]
) -> set[str]:
    """Returns the module names read in annotated assignments under `node`.

    Args:
        node: A function or class definition.
        table: The symbol table of the scope `node` opens.
        outer: The tables of the functions enclosing `node`, outermost first,
            whose locals a name in `node` can resolve to.
    """
    refs: set[str] = set()
    for child in _scope_nodes(node):
        if isinstance(child, ast.AnnAssign):
            refs |= {
                name.id
                for name in ast.walk(child.annotation)
                if isinstance(name, ast.Name) and _reads_global(name.id, table, outer)
            }
        elif isinstance(child, _DefNode):
            inner = _scope_table(table, child)
            if inner is None:
                continue
            enclosing = (*outer, table) if table.get_type() == "function" else outer
            refs |= _annotated_assignment_refs(child, inner, enclosing)
    return refs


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


def _reads_global(
    name: str, table: symtable.SymbolTable, outer: tuple[symtable.SymbolTable, ...]
) -> bool:
    """Reports whether `name`, read in the scope of `table`, is a module name.

    A scope that lists `name` decides it. On 3.14 a name read only in an
    annotation is missing from its scope, so it resolves to the module unless
    an enclosing function binds it.
    """
    try:
        return table.lookup(name).is_global()
    except KeyError:
        return not any(_binds_locally(enclosing, name) for enclosing in outer)


def _binds_locally(table: symtable.SymbolTable, name: str) -> bool:
    """Reports whether the scope of `table` binds `name` locally."""
    try:
        return table.lookup(name).is_local()
    except KeyError:
        return False


def _scope_nodes(node: _DefNode) -> Iterator[ast.AST]:
    """Yields the nodes in the scope of `node`, stopping at nested scopes."""
    pending: list[ast.AST] = list(node.body)
    while pending:
        current = pending.pop()
        yield current
        if not isinstance(current, _DefNode):
            pending.extend(ast.iter_child_nodes(current))


def _scope_table(
    parent: symtable.SymbolTable, node: _DefNode
) -> symtable.SymbolTable | None:
    """Returns the table of the scope `node` opens, a child of `parent`.

    A definition is matched by name and line: its `def` or `class` line, or on
    3.11 its first decorator's. A generic definition's table sits inside a
    type-parameter table of the same name.
    """
    lines = {node.lineno, *(decorator.lineno for decorator in node.decorator_list)}
    for child in parent.get_children():
        if child.get_name() != node.name or child.get_lineno() not in lines:
            continue
        if child.get_type() in _SCOPE_TYPES:
            return child
        return next(
            (
                inner
                for inner in child.get_children()
                if inner.get_name() == node.name and inner.get_type() in _SCOPE_TYPES
            ),
            None,
        )
    return None
