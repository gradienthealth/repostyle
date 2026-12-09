"""Checks for records unpacked into plain tuples.

RS079 flags a tuple literal that reads every field of a first-party dataclass
or `NamedTuple` in declaration order off one variable. Passing or comparing the
record keeps the type's name and invariants intact; `dataclasses.astuple` (or
`tuple` for a `NamedTuple`) states the intent explicitly when a plain tuple is
required.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from pathlib import Path

from repostyle.rules._class_index import ClassFacts, PackageIndex, build_index
from repostyle.rules._violation import RS_RECORD_UNPACKED_TO_TUPLE, Violation

_EXCLUDED_BASES = frozenset({"self", "cls", "mcs"})
_MIN_TUPLE_ELEMENTS = 2


def check_record_unpacked_to_tuple(
    files: Sequence[tuple[Path, str]],
) -> Iterator[tuple[Path, Violation]]:
    """Flags a tuple literal unpacking every field of a first-party record.

    A tuple expression of at least two elements in a non-test Python module
    fires when every element is an attribute read on the same bare name (other
    than `self`, `cls`, or `mcs`) and the attribute names match, in declaration
    order, the complete field list of a first-party dataclass or `NamedTuple`
    defined in the repository (`ClassVar`, `InitVar`, and `KW_ONLY` excluded).
    Partial or reordered field tuples, mixed base names, assignment targets,
    and test modules are skipped.
    """
    if not files:
        return
    index = build_index(files)
    if not index.records:
        return
    for path, tree, _ in index.sources:
        for node in ast.walk(tree):
            unpacked = _unpacked_attributes(node)
            if unpacked is None:
                continue
            name, fields = unpacked
            candidates = index.records.get(fields)
            if not candidates:
                continue
            record = _matching_record(candidates, path, index)
            yield path, _violation(node, name, record)


def _matching_record(
    candidates: Sequence[ClassFacts], path: Path, index: PackageIndex
) -> ClassFacts:
    """Picks the candidate defined or imported in `path`, else first sorted."""
    for candidate in candidates:
        if candidate.path == path:
            return candidate
    bound = index.first_party_names.get(path, frozenset())
    for candidate in candidates:
        if candidate.node.name in bound:
            return candidate
    return min(candidates, key=lambda item: item.node.name)


def _unpacked_attributes(node: ast.AST) -> tuple[str, tuple[str, ...]] | None:
    """Returns `(base, attrs)` for a tuple reading fields off one bare name."""
    if (
        not isinstance(node, ast.Tuple)
        or not isinstance(node.ctx, ast.Load)
        or len(node.elts) < _MIN_TUPLE_ELEMENTS
    ):
        return None
    base: str | None = None
    attrs: list[str] = []
    for element in node.elts:
        if not isinstance(element, ast.Attribute) or not isinstance(
            element.value, ast.Name
        ):
            return None
        if base is None:
            base = element.value.id
        elif element.value.id != base:
            return None
        attrs.append(element.attr)
    if base is None or base in _EXCLUDED_BASES:
        return None
    return base, tuple(attrs)


def _violation(node: ast.AST, name: str, record: ClassFacts) -> Violation:
    """Builds the RS079 finding for an unpacked record tuple."""
    alternative = (
        f"`tuple({name})`"
        if record.is_named_tuple
        else f"`dataclasses.astuple({name})`"
    )
    return Violation(
        node.lineno,  # type: ignore[attr-defined]
        node.col_offset + 1,  # type: ignore[attr-defined]
        RS_RECORD_UNPACKED_TO_TUPLE,
        f"unpacks '{name}' into a tuple matching every field of "
        f"'{record.node.name}'; pass or compare '{name}' itself, or use "
        f"{alternative} where a plain tuple is required",
    )
