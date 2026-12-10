"""Scope-binding and verified `override` import helpers for RS080.

Reads the names each class or function scope binds, so bare builtins count as
shadowed only when bound in the module or an enclosing scope rather than an
unrelated sibling function. Also resolves module-level
`typing`/`typing_extensions` `override` imports across single or multi-branch
(`try/except`, `if sys.version_info`) forms.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Mapping

from repostyle._ast_helpers import (
    SCOPE_DEF_NODES,
    ScopeDefNode,
)
from repostyle._bindings import binding_counts, scope_bindings
from repostyle.rules.records._record_imports import ModuleParts

_OVERRIDE_MODULES = frozenset({"typing", "typing_extensions"})


def definition_scope_bindings(node: ScopeDefNode) -> frozenset[str]:
    """Returns names a def or class binds: its type params and own namespace.

    A function's own namespace holds its parameters.
    """
    return type_param_names(node) | scope_bindings(node).local_names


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
        if isinstance(node, SCOPE_DEF_NODES):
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
    total_counts = binding_counts(tree.body)
    return {
        name: (("typing",), "override")
        for name, count in override_counts.items()
        if count == total_counts.get(name, 0)
    }
