"""Digest rule: a stored hash is taken over values, not attribute names.

RS076 flags a `hashlib` or `hmac` digest whose input carries an object's
attribute names, through `dataclasses.asdict`, `vars`, or `__dict__`. Such a
digest changes whenever a field is renamed, so every ID or fingerprint stored
from it silently stops matching.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

from repostyle._shared import _parse_python, _walk_tree
from repostyle.rules._violation import RS_FIELD_NAME_DIGEST, Violation

_HMAC_DIGESTS = frozenset({"hmac.new", "hmac.digest"})
_SCOPES = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

# Maps a name a module binds by import to the dotted path it imports
_Imports = dict[str, str]


def check_field_name_digest(path: Path, source: str) -> Iterator[Violation]:
    """Flags a digest taken over `dataclasses.asdict`, `vars`, or `__dict__`.

    Each of these maps an object's attribute names to its values, so a digest
    of the mapping, or of `json.dumps` of it, depends on the names: renaming a
    field changes every ID or fingerprint the digest produced, and stored ones
    stop matching without any error. Hashing an ordered list of the field
    values keeps the digest stable across renames.

    A digest is a call to a `hashlib` constructor or function, to `hmac.new` or
    `hmac.digest`, or to `.update` on a name assigned from one of those. The
    rule follows the mapping through names assigned within one function or
    module body, so `payload = json.dumps(asdict(x))` followed by
    `sha256(payload.encode())` is flagged; it does not follow a value returned
    from another function. A pydantic `model_dump` is left alone, since its
    keys are usually the wire format the digest is meant to cover.
    """
    tree = _parse_python(path, source)
    if tree is None:
        return
    nodes = _walk_tree(tree)
    imports = _imports(nodes)
    for scope in nodes:
        if isinstance(scope, _SCOPES):
            yield from _scope_violations(scope, imports)


def _imports(nodes: tuple[ast.AST, ...]) -> _Imports:
    """Returns the dotted path each import among `nodes` binds to a name."""
    bound: _Imports = {}
    for node in nodes:
        if isinstance(node, ast.Import):
            bound.update(
                {alias.asname or alias.name: alias.name for alias in node.names}
            )
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            bound.update(
                {
                    alias.asname or alias.name: f"{node.module}.{alias.name}"
                    for alias in node.names
                }
            )
    return bound


def _scope_violations(scope: ast.AST, imports: _Imports) -> Iterator[Violation]:
    """Yields a violation for each digest call in one scope's own body."""
    own = tuple(_own_nodes(scope))
    keyed = _keyed_names(own, imports)
    hashers = {
        target.id
        for node in own
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Call)
        and _is_digest_call(node.value, imports)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    for node in own:
        if not isinstance(node, ast.Call):
            continue
        if _is_digest_call(node, imports) or _is_hasher_update(node, hashers):
            source = _keyed_argument(node, imports, keyed)
            if source is not None:
                yield Violation(
                    node.lineno,
                    node.col_offset + 1,
                    RS_FIELD_NAME_DIGEST,
                    f"digest covers the attribute names in `{source}`, so "
                    "renaming a field changes it; hash an ordered list of "
                    "the values instead",
                )


def _is_digest_call(node: ast.Call, imports: _Imports) -> bool:
    """Returns whether a call computes a `hashlib` or `hmac` digest."""
    called = _qualified(node.func, imports)
    if called is None:
        return False
    return called.startswith("hashlib.") or called in _HMAC_DIGESTS


def _is_hasher_update(node: ast.Call, hashers: set[str]) -> bool:
    """Returns whether a call is `.update` on a name holding a hash object."""
    func = node.func
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "update"
        and isinstance(func.value, ast.Name)
        and func.value.id in hashers
    )


def _keyed_argument(
    call: ast.Call, imports: _Imports, keyed: dict[str, str]
) -> str | None:
    """Returns the source text of an attribute-name mapping a call is passed.

    Only the arguments are searched, so the receiver of `hasher.update(...)`
    does not count.
    """
    for argument in (*call.args, *call.keywords):
        source = _keyed_source(argument, imports, keyed)
        if source is not None:
            return source
    return None


def _keyed_names(own: tuple[ast.AST, ...], imports: _Imports) -> dict[str, str]:
    """Maps each name holding an attribute-name mapping to that mapping.

    The search repeats until no assignment adds a name, so a chain of
    assignments carries the mapping whatever order the statements run in.
    """
    assignments = [
        (target, node.value)
        for node in own
        if isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign)
        and node.value is not None
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
    ]
    keyed: dict[str, str] = {}
    changed = True
    while changed:
        changed = False
        for target, value in assignments:
            name = _base_name(target)
            if name is None or name in keyed:
                continue
            source = _keyed_source(value, imports, keyed)
            if source is not None:
                keyed[name] = source
                changed = True
    return keyed


def _base_name(target: ast.expr) -> str | None:
    """Returns the name an assignment target binds or updates in place."""
    while isinstance(target, ast.Subscript):
        target = target.value
    return target.id if isinstance(target, ast.Name) else None


def _keyed_source(
    expression: ast.AST, imports: _Imports, keyed: dict[str, str]
) -> str | None:
    """Returns the source text of an attribute-name mapping in `expression`.

    A name assigned such a mapping resolves to the mapping it was assigned.
    """
    for node in ast.walk(expression):
        if _is_field_map(node, imports):
            return ast.unparse(node)
        if isinstance(node, ast.Name) and node.id in keyed:
            return keyed[node.id]
    return None


def _is_field_map(node: ast.AST, imports: _Imports) -> bool:
    """Returns whether `node` builds a mapping keyed by attribute names."""
    if isinstance(node, ast.Attribute):
        return node.attr == "__dict__"
    if not isinstance(node, ast.Call):
        return False
    if isinstance(node.func, ast.Name) and node.func.id == "vars":
        return len(node.args) == 1
    return _qualified(node.func, imports) == "dataclasses.asdict"


def _own_nodes(scope: ast.AST) -> Iterator[ast.AST]:
    """Yields the nodes in a scope's body, stopping at nested scopes."""
    pending = list(ast.iter_child_nodes(scope))
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, _SCOPES):
            pending.extend(ast.iter_child_nodes(node))


def _qualified(func: ast.expr, imports: _Imports) -> str | None:
    """Returns the dotted path a called name or `module.name` resolves to."""
    if isinstance(func, ast.Name):
        return imports.get(func.id)
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        module = imports.get(func.value.id)
        return None if module is None else f"{module}.{func.attr}"
    return None
