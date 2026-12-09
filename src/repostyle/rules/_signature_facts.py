"""What a top-level definition shows callers beyond its own name.

RS029 reads these facts to treat a name as public when callers meet it without
naming it: a type a public signature mentions, or an exception class.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from repostyle._ast_helpers import parse_annotation_string

_EXCEPTION_SUFFIXES = ("Error", "Exception", "Warning")


@dataclass(frozen=True)
class SignatureFacts:
    """What one module's top-level definitions show callers."""

    refs: Mapping[str, frozenset[str]] = field(
        default_factory=dict[str, frozenset[str]]
    )
    """Each top-level name mapped to the names its signatures mention.

    The signatures of every definition of a name are merged, so the stubs of an
    `@overload` count.
    """
    exceptions: frozenset[str] = frozenset()
    """Top-level classes that derive from an exception type."""


def signature_facts(tree: ast.Module) -> SignatureFacts:
    """Collects the signature references and exception classes of a module."""
    refs: dict[str, set[str]] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            refs.setdefault(node.name, set()).update(_definition_refs(node))
    return SignatureFacts(
        refs={name: frozenset(targets) for name, targets in refs.items()},
        exceptions=frozenset(_exception_classes(tree)),
    )


def _definition_refs(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
) -> set[str]:
    """Returns the names a definition's signature mentions.

    A function's signature is its parameter and return annotations. A class's
    is the annotations of its public fields and the signatures of its public
    and dunder methods.
    """
    if not isinstance(node, ast.ClassDef):
        arguments = node.args
        parameters = [
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
            arguments.vararg,
            arguments.kwarg,
        ]
        annotations = [p.annotation for p in parameters if p is not None]
        return _annotation_refs([*annotations, node.returns])
    names: set[str] = set()
    for item in node.body:
        if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
            if _is_public_member(item.name):
                names |= _definition_refs(item)
        elif (
            isinstance(item, ast.AnnAssign)
            and isinstance(item.target, ast.Name)
            and _is_public_member(item.target.id)
        ):
            names |= _annotation_refs([item.annotation])
    return names


def _annotation_refs(annotations: Sequence[ast.expr | None]) -> set[str]:
    """Returns the names the annotations mention, inside string ones too."""
    names: set[str] = set()
    for annotation in annotations:
        if annotation is None:
            continue
        for node in ast.walk(annotation):
            if isinstance(node, ast.Name):
                names.add(node.id)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                names |= _string_annotation_refs(node.value)
    return names


def _exception_classes(tree: ast.Module) -> set[str]:
    """Returns the top-level classes that derive from an exception type.

    A base counts when its final name ends in `Error`, `Exception`, or
    `Warning`, or names an exception class defined earlier in the module.
    """
    exceptions: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and any(
            _is_exception_base(base, exceptions) for base in node.bases
        ):
            exceptions.add(node.name)
    return exceptions


def _is_exception_base(base: ast.expr, exceptions: set[str]) -> bool:
    """Reports whether a base names an exception type."""
    if isinstance(base, ast.Attribute):
        name = base.attr
    elif isinstance(base, ast.Name):
        name = base.id
    else:
        return False
    return name in exceptions or name.endswith(_EXCEPTION_SUFFIXES)


def _is_public_member(name: str) -> bool:
    """Reports whether a class member name is public or a dunder."""
    return not name.startswith("_") or (name.startswith("__") and name.endswith("__"))


def _string_annotation_refs(text: str) -> set[str]:
    """Returns the names a string annotation mentions, if it parses."""
    parsed = parse_annotation_string(text)
    return set() if parsed is None else _annotation_refs([parsed])
