"""Conservative first-party record field index for RS079.

Builds on `PackageIndex` without re-parsing files. Resolves plain single- or
multi-level dataclass inheritance with no field overrides, skipping any class
whose hierarchy has duplicate/overridden field names, string field annotations,
`ClassVar`/`InitVar` mentions, unresolvable bases, or aliased typing or
dataclasses imports in its defining file.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path

from repostyle.rules._class_index import PackageIndex, _is_dataclass
from repostyle.rules._record_annotations import (
    classify_field_annotation,
    dotted_parts,
    simple_name,
    unwrap_optional,
)
from repostyle.rules._record_imports import (
    ModuleImports,
    ModuleParts,
    collect_imports,
)

_IGNORED_BASES = frozenset({"Generic", "object"})
_MIN_RECORD_FIELDS = 2

_ClassKey = tuple[Path, str]


@dataclass(frozen=True)
class RecordInfo:
    """One first-party dataclass or `NamedTuple` with its ordered fields."""

    path: Path
    """The module defining the record class."""
    name: str
    """The record class's simple name."""
    fields: tuple[str, ...]
    """Complete ordered field list, including inherited dataclass fields."""


@dataclass
class RecordIndex:
    """Resolves record classes and type annotations across a package."""

    sources: list[tuple[Path, ast.Module, str]]
    """Non-test modules reused from `PackageIndex`."""
    _by_path: dict[Path, dict[str, _RawClass]]
    _by_name: dict[str, list[_RawClass]]
    _imports: dict[Path, ModuleImports]
    _records: dict[_ClassKey, RecordInfo]
    _field_cache: dict[_ClassKey, tuple[str, ...] | None] = field(default_factory=dict)

    def populate_records(self) -> None:
        """Resolves inherited record fields for every class in the index."""
        for path_classes in self._by_path.values():
            for raw in path_classes.values():
                fields = self._resolve_fields(raw, frozenset())
                if fields is not None and len(fields) >= _MIN_RECORD_FIELDS:
                    self._records[(raw.path, raw.node.name)] = RecordInfo(
                        raw.path, raw.node.name, fields
                    )

    def resolve_annotation(
        self, annotation: ast.expr | None, path: Path
    ) -> RecordInfo | None:
        """Resolves a parameter or local annotation directly to a record."""
        return self.resolve_type_expr(unwrap_optional(annotation), path)

    def resolve_constructor(self, call: ast.Call, path: Path) -> RecordInfo | None:
        """Resolves a constructor call expression to a record class."""
        return self.resolve_type_expr(call.func, path)

    def resolve_type_expr(self, expr: ast.expr | None, path: Path) -> RecordInfo | None:
        """Resolves a class expression in `path` to a `RecordInfo`."""
        raw = self._resolve_raw_class(expr, path)
        if raw is None:
            return None
        return self._records.get((raw.path, raw.node.name))

    def _compute_fields(
        self, raw: _RawClass, visiting: frozenset[_ClassKey]
    ) -> tuple[str, ...] | None:
        """Computes complete field order, skipping overrides or unsafe defs."""
        imported = self._imports.get(raw.path)
        if imported is not None and imported.has_aliased_typing_import:
            return None
        node = raw.node
        if _is_named_tuple(node):
            is_valid = all(_is_named_tuple_base(base) for base in node.bases)
            return _own_fields(node) if is_valid else None
        if not _is_dataclass(node):
            return None
        inherited = self._inherited_dataclass_fields(raw, visiting)
        if inherited is None:
            return None
        own = _own_fields(node)
        if own is None:
            return None
        return _merge_disjoint(inherited, own)

    def _inherited_dataclass_fields(
        self, raw: _RawClass, visiting: frozenset[_ClassKey]
    ) -> tuple[str, ...] | None:
        """Collects dataclass base fields with no overrides, or `None`."""
        collected: tuple[str, ...] = ()
        for base in reversed(raw.node.bases):
            if _is_ignored_base(base):
                continue
            base_raw = self._resolve_raw_class(base, raw.path)
            if base_raw is None or not _is_dataclass(base_raw.node):
                return None
            base_fields = self._resolve_fields(base_raw, visiting)
            if base_fields is None:
                return None
            merged = _merge_disjoint(collected, base_fields)
            if merged is None:
                return None
            collected = merged
        return collected

    def _resolve_attribute(self, node: ast.Attribute, path: Path) -> _RawClass | None:
        """Resolves a module-qualified class reference such as `mod.Record`."""
        imported = self._imports.get(path)
        if imported is None:
            return None
        prefix = dotted_parts(node.value)
        if not prefix or prefix[0] not in imported.modules:
            return None
        mod_parts = imported.modules[prefix[0]] + prefix[1:]
        return _pick_candidate(self._by_name.get(node.attr, ()), mod_parts)

    def _resolve_fields(
        self, raw: _RawClass, visiting: frozenset[_ClassKey]
    ) -> tuple[str, ...] | None:
        """Resolves one class's full ordered record fields, or `None`."""
        key = (raw.path, raw.node.name)
        if key in self._field_cache:
            return self._field_cache[key]
        if key in visiting:
            return None
        fields = self._compute_fields(raw, visiting | {key})
        self._field_cache[key] = fields
        return fields

    def _resolve_name(self, name: str, path: Path) -> _RawClass | None:
        """Resolves a bare class name if uniquely bound at module level."""
        imported = self._imports.get(path)
        if imported is None or name not in imported.unique_names:
            return None
        local = self._by_path.get(path, {}).get(name)
        if local is not None:
            return local
        if name not in imported.symbols:
            return None
        original, mod_parts = imported.symbols[name]
        return _pick_candidate(self._by_name.get(original, ()), mod_parts)

    def _resolve_raw_class(self, expr: ast.expr | None, path: Path) -> _RawClass | None:
        """Resolves a class or generic expression in `path` to `_RawClass`."""
        if expr is None:
            return None
        target = expr.value if isinstance(expr, ast.Subscript) else expr
        if isinstance(target, ast.Name):
            return self._resolve_name(target.id, path)
        if isinstance(target, ast.Attribute):
            return self._resolve_attribute(target, path)
        return None


def build_record_index(index: PackageIndex) -> RecordIndex:
    """Builds a `RecordIndex` over `index.sources` with inherited fields."""
    by_path: dict[Path, dict[str, _RawClass]] = {}
    by_name: dict[str, list[_RawClass]] = {}
    imports: dict[Path, ModuleImports] = {}
    for path, tree, relative in index.sources:
        mod_parts = _module_parts(relative)
        imports[path] = collect_imports(tree, relative, index.first_party_names[path])
        path_classes: dict[str, _RawClass] = {}
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                raw = _RawClass(path, mod_parts, node)
                path_classes[node.name] = raw
                by_name.setdefault(node.name, []).append(raw)
        by_path[path] = path_classes
    record_index = RecordIndex(index.sources, by_path, by_name, imports, {})
    record_index.populate_records()
    return record_index


@dataclass(frozen=True)
class _RawClass:
    """One top-level class definition collected from a non-test module."""

    path: Path
    module_parts: ModuleParts
    node: ast.ClassDef


def _is_ignored_base(base: ast.expr) -> bool:
    """Reports whether `base` is `object` or `Generic[...]`."""
    target = base.value if isinstance(base, ast.Subscript) else base
    return simple_name(target) in _IGNORED_BASES


def _is_named_tuple(node: ast.ClassDef) -> bool:
    """Reports whether a class lists `NamedTuple` among its bases."""
    return any(simple_name(base) == "NamedTuple" for base in node.bases)


def _is_named_tuple_base(base: ast.expr) -> bool:
    """Reports whether `base` is `NamedTuple`, `Generic[...]`, or `object`."""
    target = base.value if isinstance(base, ast.Subscript) else base
    name = simple_name(target)
    return name == "NamedTuple" or name in _IGNORED_BASES


def _merge_disjoint(
    existing: tuple[str, ...], additions: tuple[str, ...]
) -> tuple[str, ...] | None:
    """Concatenates two field tuples, or returns `None` on any duplicate."""
    if set(existing) & set(additions):
        return None
    return existing + additions


def _module_parts(relative: str) -> ModuleParts:
    """Splits a config-relative module path into package/module name parts."""
    parts = Path(relative).with_suffix("").parts
    return parts[:-1] if parts and parts[-1] == "__init__" else parts


def _own_fields(node: ast.ClassDef) -> tuple[str, ...] | None:
    """Returns a class body's fields, or `None` if unsafe or duplicate."""
    fields: list[str] = []
    seen: set[str] = set()
    for member in node.body:
        if not (
            isinstance(member, ast.AnnAssign) and isinstance(member.target, ast.Name)
        ):
            continue
        kind = classify_field_annotation(member.annotation)
        if kind == "skip":
            return None
        if kind == "kw_only":
            continue
        name = member.target.id
        if name in seen:
            return None
        fields.append(name)
        seen.add(name)
    return tuple(fields)


def _pick_candidate(
    candidates: tuple[_RawClass, ...] | list[_RawClass], mod_parts: ModuleParts
) -> _RawClass | None:
    """Picks a single matching class from `candidates` using `mod_parts`."""
    if len(candidates) == 1:
        return candidates[0]
    if not candidates or not mod_parts:
        return None
    matched = [
        cand
        for cand in candidates
        if len(cand.module_parts) >= len(mod_parts)
        and cand.module_parts[-len(mod_parts) :] == mod_parts
    ]
    return matched[0] if len(matched) == 1 else None
