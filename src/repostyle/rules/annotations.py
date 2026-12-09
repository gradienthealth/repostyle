"""Type-annotation shape rule: warn when a type nests subscripts too deeply.

A subscripted generic buried two deep inside others (`dict[str,
tuple[list[int], str]]`) packs a data structure into a signature that a reader
has to unpack in their head every time they meet it. Past two levels of nesting
the annotation is usually standing in for a type that wants a name -- a
`TypeAlias`, a `NamedTuple`, or a dataclass -- so the depth is a smell worth a
second look rather than a defect, and the rule warns rather than fails. A
two-level `Iterator[tuple[...]]` or `Callable[..., Iterator[...]]` is idiomatic
and left alone.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path

from repostyle._shared import _parse_python
from repostyle.rules._violation import RS_DEEPLY_NESTED_TYPE, Violation

# Two levels of subscripting (`Iterator[tuple[Path, str]]`, `dict[str,
# list[int]]`) is idiomatic and reads at a glance; the warning fires only once
# a third subscript nests inside the second. Every `ast.Subscript` layer counts
# the same -- there is no exemption for `tuple` or `Callable`, since a nested
# generic is as hard to read whatever wraps it. A PEP 604 `X | Y` union is an
# `ast.BinOp` rather than a subscript, so it adds no level of its own.
_TYPE_NESTING_LIMIT = 2

# The old-style spelling `X: TypeAlias = <type>` puts the aliased type in the
# assignment's value, not its annotation, so the value is inspected when the
# annotation is this marker rather than a real type.
_TYPE_ALIAS_MARKER = "TypeAlias"

# `type X = <type>`, the PEP 695 spelling, parses to this node only on Python
# 3.12+; it is absent from the 3.11 `ast` module, so it is resolved by name and
# skipped where the running interpreter has no such node.
_TYPE_ALIAS_NODE = getattr(ast, "TypeAlias", None)

_TYPING_MODULES = frozenset({"typing", "typing_extensions"})
_FINAL_KIND = "final"
_TYPING_MOD_KIND = "typing_mod"
_OTHER_KIND = "other"
_SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

_ScopeEnv = Mapping[str, str]
_ScopedAnnotation = tuple[ast.expr, _ScopeEnv]


def check_deeply_nested_type(path: Path, source: str) -> Iterator[Violation]:
    """Flags a type annotation that nests subscripted generics too deeply.

    Every `ast.Subscript` layer counts one level of depth except an outer
    `Final[...]` qualifier, which marks binding constancy rather than adding a
    generic layer and is resolved in the annotation's enclosing scope. An
    annotation nesting subscripts past the limit of two --
    `list[tuple[int, list[str]]]`, `dict[str, tuple[Callable[..., None],
    ...]]` -- is reported at its opening node as a warning. The check covers a
    parameter annotation, a return annotation, a variable annotation, and a
    `TypeAlias` value, in both its old-style and PEP 695 spellings. The remedy
    is to name the buried type as a `TypeAlias`, `NamedTuple`, or dataclass and
    reference the name instead.
    """
    tree = _parse_python(path, source)
    if not isinstance(tree, ast.Module):
        return
    for annotation, env in _scoped_annotation_roots(tree):
        depth = _subscript_depth(_unwrap_outer_final(annotation, env))
        if depth > _TYPE_NESTING_LIMIT:
            yield Violation(
                annotation.lineno,
                annotation.col_offset + 1,
                RS_DEEPLY_NESTED_TYPE,
                f"type annotation nests subscripts {depth} levels deep; over "
                f"the limit of {_TYPE_NESTING_LIMIT}, extract a named type (a "
                "TypeAlias, NamedTuple, or dataclass)",
            )


def _scoped_annotation_roots(tree: ast.Module) -> Iterator[_ScopedAnnotation]:
    """Yields each `(annotation, scope_env)` pair across `tree`."""
    module_env = _scope_final_env(tree.body)
    yield from _walk_scope(tree.body, module_env)


def _walk_scope(
    statements: Sequence[ast.stmt],
    env: _ScopeEnv,
    *,
    method_outer_env: _ScopeEnv | None = None,
) -> Iterator[_ScopedAnnotation]:
    """Yields annotations inside one lexical scope with its resolved `env`."""
    pending: list[ast.AST] = list(reversed(statements))
    while pending:
        node = pending.pop()
        if isinstance(node, _SCOPE_NODES):
            yield from _walk_nested_scope(node, env, method_outer_env)
        elif (root := _direct_annotation_root(node)) is not None:
            yield root, env
        else:
            pending.extend(reversed(list(ast.iter_child_nodes(node))))


def _walk_nested_scope(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
    env: _ScopeEnv,
    method_outer_env: _ScopeEnv | None,
) -> Iterator[_ScopedAnnotation]:
    """Yields annotations for a nested `def` or `class` and its body."""
    if isinstance(node, ast.ClassDef):
        class_env = {**env, **_scope_final_env(node.body)}
        yield from _walk_scope(node.body, class_env, method_outer_env=env)
        return
    yield from _function_signature_annotations(node, env)
    outer = env if method_outer_env is None else method_outer_env
    body_env = {**outer, **_scope_final_env(node.body, _param_names(node.args))}
    yield from _walk_scope(node.body, body_env)


def _direct_annotation_root(node: ast.AST) -> ast.expr | None:
    """Returns the type expression attached directly to a statement, if any."""
    if isinstance(node, ast.AnnAssign):
        return _alias_value_or_annotation(node)
    if _TYPE_ALIAS_NODE is not None and isinstance(node, _TYPE_ALIAS_NODE):
        return node.value
    return None


def _alias_value_or_annotation(node: ast.AnnAssign) -> ast.expr | None:
    """Returns the type an annotated assignment carries, or `None`.

    An `X: TypeAlias = <type>` alias carries its type in the value; every other
    annotated assignment carries it in the annotation. A bare `x: int` with no
    value is still the type in the annotation.
    """
    if _is_type_alias_marker(node.annotation) and node.value is not None:
        return node.value
    return node.annotation


def _function_signature_annotations(
    node: ast.FunctionDef | ast.AsyncFunctionDef, env: _ScopeEnv
) -> Iterator[_ScopedAnnotation]:
    """Yields parameter and return annotations of `node` in enclosing `env`."""
    for arg in _all_args(node.args):
        if arg.annotation is not None:
            yield arg.annotation, env
    if node.returns is not None:
        yield node.returns, env


def _is_type_alias_marker(node: ast.expr) -> bool:
    """Reports whether an annotation is a plain/dotted `TypeAlias` marker."""
    if isinstance(node, ast.Name):
        return node.id == _TYPE_ALIAS_MARKER
    return isinstance(node, ast.Attribute) and node.attr == _TYPE_ALIAS_MARKER


def _param_names(args: ast.arguments) -> list[str]:
    """Returns all parameter names bound by a function's signature."""
    return [arg.arg for arg in _all_args(args)]


def _all_args(args: ast.arguments) -> list[ast.arg]:
    """Returns every `ast.arg` node in a function signature."""
    result = [*args.posonlyargs, *args.args, *args.kwonlyargs]
    if args.vararg is not None:
        result.append(args.vararg)
    if args.kwarg is not None:
        result.append(args.kwarg)
    return result


def _scope_final_env(
    statements: Sequence[ast.stmt], extra_other: Iterable[str] = ()
) -> dict[str, str]:
    """Classifies names bound directly in one scope for `Final` resolution."""
    finals: set[str] = set()
    typing_mods: set[str] = set()
    other: set[str] = set(extra_other)
    pending: list[ast.AST] = list(statements)
    while pending:
        node = pending.pop()
        if isinstance(node, ast.Import):
            mods, non_typing = _classify_scope_import(node)
            typing_mods.update(mods)
            other.update(non_typing)
        elif isinstance(node, ast.ImportFrom):
            imported_finals, non_typing = _classify_scope_import_from(node)
            finals.update(imported_finals)
            other.update(non_typing)
        elif isinstance(node, _SCOPE_NODES):
            other.add(node.name)
        else:
            other.update(_scope_non_import_bindings(node))
            pending.extend(ast.iter_child_nodes(node))
    env: dict[str, str] = dict.fromkeys(finals, _FINAL_KIND)
    env.update(dict.fromkeys(typing_mods, _TYPING_MOD_KIND))
    env.update(dict.fromkeys(other | finals & typing_mods, _OTHER_KIND))
    return env


def _classify_scope_import(node: ast.Import) -> tuple[set[str], set[str]]:
    """Splits `import` aliases into `(typing_modules, other_names)`."""
    typing_mods: set[str] = set()
    other: set[str] = set()
    for alias in node.names:
        bound = (alias.asname or alias.name).split(".")[0]
        target = alias.name if alias.asname else alias.name.split(".")[0]
        if target in _TYPING_MODULES:
            typing_mods.add(bound)
        else:
            other.add(bound)
    return typing_mods, other


def _classify_scope_import_from(node: ast.ImportFrom) -> tuple[set[str], set[str]]:
    """Splits `from ... import` aliases into `(final_names, other_names)`."""
    finals: set[str] = set()
    other: set[str] = set()
    is_typing = node.level == 0 and node.module in _TYPING_MODULES
    for alias in node.names:
        if alias.name == "*":
            continue
        bound = alias.asname or alias.name
        if is_typing and alias.name == "Final":
            finals.add(bound)
        else:
            other.add(bound)
    return finals, other


def _scope_non_import_bindings(node: ast.AST) -> Iterator[str]:
    """Yields non-import names bound at `node` within a single scope."""
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
        yield node.id
    elif (isinstance(node, ast.ExceptHandler) and node.name is not None) or (
        isinstance(node, ast.MatchAs | ast.MatchStar) and node.name is not None
    ):
        yield node.name
    elif isinstance(node, ast.MatchMapping) and node.rest is not None:
        yield node.rest


def _subscript_depth(node: ast.AST) -> int:
    """Returns the deepest run of nested `ast.Subscript` nodes in a subtree."""
    deepest_child = max(
        (_subscript_depth(child) for child in ast.iter_child_nodes(node)),
        default=0,
    )
    if isinstance(node, ast.Subscript):
        return deepest_child + 1
    return deepest_child


def _unwrap_outer_final(annotation: ast.expr, env: Mapping[str, str]) -> ast.expr:
    """Strips one outer `Final[...]` wrapper resolved in `env`."""
    if not isinstance(annotation, ast.Subscript):
        return annotation
    target = annotation.value
    if isinstance(target, ast.Name):
        kind = env.get(target.id)
        if kind == _FINAL_KIND or (kind is None and target.id == "Final"):
            return annotation.slice
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
        kind = env.get(target.value.id)
        if target.attr == "Final" and (
            kind == _TYPING_MOD_KIND
            or (kind is None and target.value.id in _TYPING_MODULES)
        ):
            return annotation.slice
    return annotation
