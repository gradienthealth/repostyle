"""Python's name-binding rules, read from a syntax tree.

A name is bound in a scope by an assignment target, including an augmented
assignment and an annotation with no value, a `del` target, a `for` or `with`
target, a walrus, an import, a `def` or `class` statement, a `type` statement,
an `except ... as` clause, and a `match` capture. A comprehension binds its
loop targets in its own scope, while a walrus inside it binds in the nearest
enclosing scope that is not a comprehension. A name a scope declares `global`
or `nonlocal` is bound in the scope the declaration names, not in the declaring
scope.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass

from repostyle._ast_helpers import (
    COMPREHENSION_NODES,
    SCOPE_DEF_NODES,
    ScopeDefNode,
    definition_header_nodes,
    import_bound_names,
    is_type_alias,
)

# The nodes that bind the identifier in their `name` field, when it is set
_NAME_BINDERS = (
    *SCOPE_DEF_NODES,
    ast.ExceptHandler,
    ast.MatchAs,
    ast.MatchStar,
    ast.TypeVar,
    ast.ParamSpec,
    ast.TypeVarTuple,
)


@dataclass(frozen=True)
class BindingSites:
    """The names a scope's own code binds, and the names it declares outer."""

    counts: Mapping[str, int]
    """Each name a binding site in the scope's own code binds, with its count.

    A name declared `global` or `nonlocal` is counted here too, since the site
    still binds it, though in an outer scope.
    """
    declared_global: frozenset[str]
    """Names the scope declares `global`."""
    declared_nonlocal: frozenset[str]
    """Names the scope declares `nonlocal`."""

    @property
    def local_names(self) -> frozenset[str]:
        """Names bound in the scope's own namespace."""
        outer = self.declared_global | self.declared_nonlocal
        return frozenset(name for name in self.counts if name not in outer)


def scope_bindings(scope: ast.Module | ScopeDefNode) -> BindingSites:
    """Collects the bindings and declarations of one module, def, or class.

    A function's parameters count as its bindings. A module also counts the
    sites where a nested scope binds a name it declares `global`, and its own
    `global` statements, which change nothing, are dropped. Type parameters are
    bound in a scope of their own and are not counted.
    """
    own = body_bindings(scope.body)
    counts = Counter(own.counts)
    if isinstance(scope, ast.Module):
        counts.update(nested_global_writes(scope))
        return BindingSites(counts, frozenset(), frozenset())
    if not isinstance(scope, ast.ClassDef):
        counts.update(_parameter_names(scope.args))
    return BindingSites(counts, own.declared_global, own.declared_nonlocal)


def nested_global_writes(tree: ast.Module) -> Mapping[str, int]:
    """Counts the binding sites of `global`-declared names in nested scopes.

    Each such site binds the name in the module's namespace.
    """
    counts: Counter[str] = Counter()
    if not any(isinstance(node, ast.Global) for node in ast.walk(tree)):
        return counts
    pending = [n for n in scope_nodes(tree.body) if isinstance(n, SCOPE_DEF_NODES)]
    while pending:
        scope = pending.pop()
        own = body_bindings(scope.body)
        counts.update({name: own.counts[name] for name in own.declared_global})
        pending.extend(
            n for n in scope_nodes(scope.body) if isinstance(n, SCOPE_DEF_NODES)
        )
    return +counts


def body_bindings(statements: Iterable[ast.AST]) -> BindingSites:
    """Collects the bindings and declarations of one scope's statements.

    Nested function, lambda, and class bodies are left to their own scopes,
    though the decorators, defaults, bases, and keywords in their headers are
    evaluated, and can bind, here.
    """
    counts: Counter[str] = Counter()
    declared_global: set[str] = set()
    declared_nonlocal: set[str] = set()
    for node in scope_nodes(statements):
        if isinstance(node, ast.Global):
            declared_global.update(node.names)
        elif isinstance(node, ast.Nonlocal):
            declared_nonlocal.update(node.names)
        else:
            counts.update(node_bindings(node))
    return BindingSites(
        counts, frozenset(declared_global), frozenset(declared_nonlocal)
    )


def binding_counts(nodes: Iterable[ast.AST]) -> Mapping[str, int]:
    """Counts every binding site at or beneath `nodes`, in every scope.

    Parameters and type parameters count as binding sites, as do comprehension
    targets. A star import binds no name it can count.
    """
    counts: Counter[str] = Counter()
    pending: list[ast.AST] = list(nodes)
    while pending:
        node = pending.pop()
        counts.update(node_bindings(node))
        pending.extend(ast.iter_child_nodes(node))
    return counts


def node_bindings(node: ast.AST) -> Iterator[str]:
    """Yields the names `node` itself binds, in whichever scope holds it.

    An `ast.arg` binds its parameter, and a type parameter binds its name.
    `global` and `nonlocal` declare rather than bind, so they yield nothing.
    """
    if isinstance(node, ast.Name):
        if isinstance(node.ctx, ast.Store | ast.Del):
            yield node.id
    elif isinstance(node, ast.arg):
        yield node.arg
    elif isinstance(node, _NAME_BINDERS):
        if node.name is not None:
            yield node.name
    elif isinstance(node, ast.Import | ast.ImportFrom):
        yield from import_bound_names(node)
    elif isinstance(node, ast.MatchMapping) and node.rest is not None:
        yield node.rest


def scope_nodes(statements: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """Yields the nodes that run in the scope `statements` belong to.

    A nested `def` or `class` is yielded itself, for the name it binds, with
    its header expressions; a lambda yields its defaults; a comprehension
    yields only the walrus targets that bind outside it; and a `type` statement
    yields only its name, since its value and type parameters run in scopes of
    their own.
    """
    pending: list[ast.AST] = list(statements)
    while pending:
        node = pending.pop()
        if isinstance(node, (*SCOPE_DEF_NODES, ast.Lambda)):
            yield node
            pending.extend(definition_header_nodes(node))
        elif isinstance(node, COMPREHENSION_NODES):
            yield from _comprehension_walrus_targets(node)
        elif is_type_alias(node):
            yield node.name
        else:
            yield node
            pending.extend(ast.iter_child_nodes(node))


def _comprehension_walrus_targets(node: ast.AST) -> Iterator[ast.Name]:
    """Yields the walrus targets a comprehension binds in its outer scope."""
    pending = list(ast.iter_child_nodes(node))
    while pending:
        current = pending.pop()
        if isinstance(current, (*SCOPE_DEF_NODES, ast.Lambda)):
            pending.extend(definition_header_nodes(current))
            continue
        if isinstance(current, ast.NamedExpr):
            yield current.target
        pending.extend(ast.iter_child_nodes(current))


def _parameter_names(arguments: ast.arguments) -> Iterator[str]:
    """Yields the name of every parameter in `arguments`."""
    regular = (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)
    extras = (arguments.vararg, arguments.kwarg)
    yield from (argument.arg for argument in regular)
    yield from (argument.arg for argument in extras if argument is not None)
