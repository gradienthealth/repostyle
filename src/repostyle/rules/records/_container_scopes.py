"""Scope-binding and verified `override` import helpers for RS080.

Collects direct name bindings per scope iteratively (module, class, or
function) so bare builtins count as shadowed only when bound in the module or
an enclosing scope rather than an unrelated sibling function. Also resolves
module-level `typing`/`typing_extensions` `override` imports across single or
multi-branch (`try/except`, `if sys.version_info`) forms.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence

from repostyle.rules.records._record_imports import ModuleParts, count_bindings

_COMP_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_OVERRIDE_MODULES = frozenset({"typing", "typing_extensions"})
_SCOPE_DEF_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def class_scope_bindings(node: ast.ClassDef) -> frozenset[str]:
    """Returns names bound directly in the class's type params or body."""
    return type_param_names(node) | direct_scope_bindings(node.body)


def function_scope_bindings(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> frozenset[str]:
    """Returns names bound by the function's type params, args, or own body."""
    args = node.args
    params = [
        *(arg.arg for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs)),
        *(arg.arg for arg in (args.vararg, args.kwarg) if arg is not None),
    ]
    return type_param_names(node) | frozenset(params) | direct_scope_bindings(node.body)


def direct_scope_bindings(statements: Sequence[ast.stmt]) -> frozenset[str]:
    """Collects names bound directly in `statements`, not in inner scopes."""
    bound: set[str] = set()
    pending: list[ast.AST] = list(statements)
    while pending:
        node = pending.pop()
        if isinstance(node, _SCOPE_DEF_NODES):
            bound.add(node.name)
            pending.extend(_definition_header_nodes(node))
        elif isinstance(node, ast.Lambda):
            pending.extend(_definition_header_nodes(node))
        elif isinstance(node, _COMP_NODES):
            bound.update(_walrus_targets(node))
        else:
            bound.update(_direct_node_bindings(node))
            pending.extend(ast.iter_child_nodes(node))
    return frozenset(bound)


def type_param_names(node: ast.AST) -> frozenset[str]:
    """Returns PEP 695 type-parameter names declared on `node`."""
    return frozenset(
        param.name
        for param in getattr(node, "type_params", ())
        if isinstance(getattr(param, "name", None), str)
    )


def verified_override_symbols(
    tree: ast.Module,
) -> Mapping[str, tuple[ModuleParts, str]]:
    """Resolves module-level `typing`/`typing_extensions` `override` imports.

    Handles both single imports and multi-branch fallbacks (`try/except
    ImportError`, `if sys.version_info`), trusting a name only when every
    binding of that name in the file imports `override` from `typing` or
    `typing_extensions`.
    """
    override_counts: Counter[str] = Counter()
    pending: list[ast.AST] = list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, _SCOPE_DEF_NODES):
            continue
        if (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and node.module in _OVERRIDE_MODULES
        ):
            for alias in node.names:
                if alias.name == "override":
                    override_counts[alias.asname or alias.name] += 1
        else:
            pending.extend(ast.iter_child_nodes(node))
    if not override_counts:
        return {}
    total_counts = count_bindings(tree.body)
    return {
        name: (("typing",), "override")
        for name, count in override_counts.items()
        if count == total_counts.get(name, 0)
    }


def _direct_node_bindings(node: ast.AST) -> Iterator[str]:
    """Yields bare names bound directly at `node`."""
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
        yield node.id
    elif isinstance(node, ast.Global | ast.Nonlocal):
        yield from node.names
    elif isinstance(node, ast.Import | ast.ImportFrom):
        yield from _import_bound_names(node)
    elif isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar):
        if node.name is not None:
            yield node.name
    elif isinstance(node, ast.MatchMapping) and node.rest is not None:
        yield node.rest


def _import_bound_names(node: ast.Import | ast.ImportFrom) -> Iterator[str]:
    """Yields local names bound by one import statement."""
    if isinstance(node, ast.Import):
        for alias in node.names:
            yield (alias.asname or alias.name).split(".")[0]
        return
    for alias in node.names:
        if alias.name != "*":
            yield alias.asname or alias.name


def _walrus_targets(node: ast.AST) -> Iterator[str]:
    """Yields walrus targets inside a comprehension outside nested scopes."""
    pending = list(ast.iter_child_nodes(node))
    while pending:
        current = pending.pop()
        if isinstance(current, (*_SCOPE_DEF_NODES, ast.Lambda)):
            pending.extend(_definition_header_nodes(current))
            continue
        if isinstance(current, ast.NamedExpr):
            yield current.target.id
        pending.extend(ast.iter_child_nodes(current))


def _definition_header_nodes(node: ast.AST) -> list[ast.AST]:
    """Returns header expressions evaluated in the enclosing scope."""
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        kw_defaults = [d for d in node.args.kw_defaults if d is not None]
        return [*node.decorator_list, *node.args.defaults, *kw_defaults]
    if isinstance(node, ast.ClassDef):
        return [*node.decorator_list, *node.bases, *node.keywords]
    if isinstance(node, ast.Lambda):
        kw_defaults = [d for d in node.args.kw_defaults if d is not None]
        return [*node.args.defaults, *kw_defaults]
    return []
