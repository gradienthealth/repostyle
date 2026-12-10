"""The module names each top-level definition's body reads."""

from __future__ import annotations

import ast
import symtable
from collections.abc import Iterable, Iterator, Mapping

from repostyle.languages import python_symbol_table

_FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef

_Comprehension = ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp

_NO_NAMES: frozenset[str] = frozenset()


def body_references(
    source: str, tree: ast.Module, names: Mapping[str, ast.stmt]
) -> Mapping[str, frozenset[str]]:
    """Maps each top-level name to the other top-level names its body reads.

    `symtable` resolves names against their scope, so a deferred body call is
    captured while a local that shadows a module name is not. A name a function
    scope reads only in the annotations of its own annotated locals is not a
    reference: CPython never evaluates such an annotation, and from Python 3.14
    `symtable` no longer reports it, so dropping it makes every version agree.
    A constant has no body and maps to the empty set.

    Args:
        source: The module's text, which `parse_python` read.
        tree: The parsed `source`.
        names: Each top-level binding name and the statement defining it.
    """
    functions = _functions_by_line(tree)
    children = {
        child.get_name(): child for child in python_symbol_table(source).get_children()
    }
    body: dict[str, frozenset[str]] = {}
    for name in names:
        refs = (
            _collect_global_refs(children[name], functions, _NO_NAMES)
            if name in children
            else set[str]()
        )
        body[name] = frozenset(refs & names.keys()) - {name}
    return body


def _collect_global_refs(
    table: symtable.SymbolTable,
    functions: Mapping[tuple[str, int], _FunctionNode],
    hidden: frozenset[str],
) -> set[str]:
    """Returns the module globals a symbol table and its nested scopes read.

    `symtable` resolves each name against its scope, so a parameter or local
    that shadows a module name is not reported -- only true global references
    are, which keeps the dependency graph free of phantom edges. A function
    scope drops the names it reads only in its own local annotations. From
    Python 3.14 the annotations of a class body sit in a child annotation scope
    that reports a class attribute it reads as global, so that scope drops the
    class's own locals, as earlier versions resolve them.

    Args:
        table: The scope to collect from.
        functions: Each function definition in the module, by name and line.
        hidden: Names this scope's own reads leave out.
    """
    names = {
        symbol.get_name() for symbol in table.get_symbols() if symbol.is_global()
    } - hidden
    if table.get_type() == "function":
        node = functions.get((table.get_name(), table.get_lineno()))
        if node is not None:
            names -= _annotation_only_names(node)
    class_locals = (
        frozenset(s.get_name() for s in table.get_symbols() if s.is_local())
        if table.get_type() == "class"
        else _NO_NAMES
    )
    for child in table.get_children():
        child_hidden = class_locals if child.get_type() == "annotation" else _NO_NAMES
        names |= _collect_global_refs(child, functions, child_hidden)
    return names


def _annotation_only_names(node: _FunctionNode) -> set[str]:
    """Returns the names the scope of `node` reads only in local annotations.

    Only the scope's own statements count; a nested function, lambda,
    comprehension, or class keeps its own reads. An augmented assignment to a
    bare name reads it.
    """
    annotated: set[str] = set()
    other: set[str] = set()
    for child, in_annotation in _own_scope_nodes(node):
        if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load):
            (annotated if in_annotation else other).add(child.id)
        elif isinstance(child, ast.AugAssign) and isinstance(child.target, ast.Name):
            other.add(child.target.id)
    return annotated - other


def _functions_by_line(tree: ast.Module) -> dict[tuple[str, int], _FunctionNode]:
    """Maps each function definition by name and each line `symtable` may give.

    `symtable` reports a decorated function at its first decorator on 3.11 and
    at its `def` line later, so both keys are recorded.
    """
    functions: dict[tuple[str, int], _FunctionNode] = {}
    for node in ast.walk(tree):
        if isinstance(node, _FunctionNode):
            for line in (node.lineno, *(d.lineno for d in node.decorator_list)):
                functions[(node.name, line)] = node
    return functions


def _own_scope_nodes(node: _FunctionNode) -> Iterator[tuple[ast.AST, bool]]:
    """Yields each node evaluated in the scope of `node`, flagging annotations.

    The flag marks a node inside the annotation of an annotated local.
    """
    pending: list[tuple[ast.AST, bool]] = [(stmt, False) for stmt in node.body]
    while pending:
        current, in_annotation = pending.pop()
        yield current, in_annotation
        for child in _same_scope_children(current):
            is_annotation = (
                isinstance(current, ast.AnnAssign) and child is current.annotation
            )
            pending.append((child, in_annotation or is_annotation))


def _same_scope_children(node: ast.AST) -> Iterable[ast.AST]:
    """Returns the children of `node` evaluated in the scope `node` sits in.

    A scope-opening node contributes only the parts its own scope does not
    evaluate, such as decorators, defaults, bases, and a comprehension's first
    iterable.
    """
    if isinstance(node, _FunctionNode):
        arguments = node.args
        signature = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
        signature += [arg for arg in (arguments.vararg, arguments.kwarg) if arg]
        return [
            *node.decorator_list,
            *arguments.defaults,
            *(default for default in arguments.kw_defaults if default is not None),
            *(arg.annotation for arg in signature if arg.annotation is not None),
            *([node.returns] if node.returns is not None else []),
        ]
    if isinstance(node, ast.Lambda):
        defaults = node.args.kw_defaults
        return [*node.args.defaults, *(d for d in defaults if d is not None)]
    if isinstance(node, ast.ClassDef):
        return [*node.decorator_list, *node.bases, *node.keywords]
    if isinstance(node, _Comprehension):
        return [node.generators[0].iter]
    return list(ast.iter_child_nodes(node))
