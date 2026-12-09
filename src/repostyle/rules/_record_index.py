"""Conservative first-party record field index for RS079.

Builds on `PackageIndex` without re-parsing files. Resolves plain single- or
multi-level dataclass inheritance iteratively (up to depth 32) with no field
overrides, skipping any class whose hierarchy has duplicate fields, unsafe
annotations, unverified decorators or bases, metaclasses, nested or non-simple
`AnnAssign` statements, star imports, or aliased typing/dataclasses imports.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path

from repostyle.rules._class_index import PackageIndex
from repostyle.rules._record_annotations import (
    dotted_parts,
    extract_own_fields,
    has_disallowed_keywords,
    is_ignored_base,
    is_verified_dataclass,
    is_verified_named_tuple,
    unwrap_optional,
)
from repostyle.rules._record_imports import (
    ModuleImports,
    ModuleParts,
    collect_imports,
)

_MAX_INHERITANCE_DEPTH = 32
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
                fields = self._resolve_fields(raw)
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

    def _finish_dataclass(
        self, bases: tuple[_RawClass, ...], own: tuple[str, ...]
    ) -> tuple[str, ...] | None:
        """Merges resolved base fields with `own`, or `None` on overlap."""
        collected: tuple[str, ...] = ()
        for base in bases:
            base_fields = self._field_cache.get((base.path, base.node.name))
            if base_fields is None:
                return None
            merged = _merge_disjoint(collected, base_fields)
            if merged is None:
                return None
            collected = merged
        return _merge_disjoint(collected, own)

    def _prepare_class(
        self, raw: _RawClass
    ) -> tuple[tuple[str, ...], tuple[_RawClass, ...]] | None:
        """Validates `raw` and returns own fields plus resolved bases."""
        imported = self._imports.get(raw.path)
        if imported is None or imported.has_aliased_typing_import:
            return None
        node = raw.node
        if has_disallowed_keywords(node):
            return None
        if is_verified_named_tuple(node, imported):
            own = extract_own_fields(node, imported.assigned_names)
            return None if own is None else (own, ())
        if not is_verified_dataclass(node, imported):
            return None
        own = extract_own_fields(node, imported.assigned_names)
        if own is None:
            return None
        bases = self._resolve_dataclass_bases(raw, imported)
        return None if bases is None else (own, bases)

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

    def _resolve_dataclass_bases(
        self, raw: _RawClass, imported: ModuleImports
    ) -> tuple[_RawClass, ...] | None:
        """Resolves non-ignored dataclass bases in inheritance order."""
        resolved: list[_RawClass] = []
        for base in reversed(raw.node.bases):
            if is_ignored_base(base, imported):
                continue
            base_raw = self._resolve_raw_class(base, raw.path)
            if base_raw is None:
                return None
            base_imported = self._imports.get(base_raw.path)
            if base_imported is None or not is_verified_dataclass(
                base_raw.node, base_imported
            ):
                return None
            resolved.append(base_raw)
        return tuple(resolved)

    def _resolve_fields(self, start: _RawClass) -> tuple[str, ...] | None:
        """Resolves ordered fields for `start` iteratively up to depth 32."""
        start_key = (start.path, start.node.name)
        if start_key in self._field_cache:
            return self._field_cache[start_key]
        active: set[_ClassKey] = set()
        pending: list[_ResolveFrame] = [_ResolveFrame(start, 0, None, None)]
        while pending:
            frame = pending.pop()
            key = (frame.raw.path, frame.raw.node.name)
            if frame.own_fields is not None:
                active.discard(key)
                self._field_cache[key] = self._finish_dataclass(
                    frame.bases or (), frame.own_fields
                )
                continue
            if (
                key in self._field_cache
                or key in active
                or frame.depth > _MAX_INHERITANCE_DEPTH
            ):
                continue
            prepared = self._prepare_class(frame.raw)
            if prepared is None:
                self._field_cache[key] = None
                continue
            own, bases = prepared
            if not bases:
                self._field_cache[key] = own
                continue
            active.add(key)
            pending.append(_ResolveFrame(frame.raw, frame.depth, own, bases))
            pending.extend(
                _ResolveFrame(base, frame.depth + 1, None, None) for base in bases
            )
        return self._field_cache.get(start_key)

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
        mod_imports = collect_imports(tree, relative, index.first_party_names[path])
        imports[path] = mod_imports
        path_classes: dict[str, _RawClass] = {}
        if not mod_imports.has_star_import:
            for node in tree.body:
                if (
                    isinstance(node, ast.ClassDef)
                    and node.name in mod_imports.unique_names
                ):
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


@dataclass(frozen=True)
class _ResolveFrame:
    """One work item on the iterative inheritance-resolution stack."""

    raw: _RawClass
    depth: int
    own_fields: tuple[str, ...] | None
    bases: tuple[_RawClass, ...] | None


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


def _pick_candidate(
    candidates: tuple[_RawClass, ...] | list[_RawClass], mod_parts: ModuleParts
) -> _RawClass | None:
    """Picks the single candidate whose module path matches `mod_parts`."""
    if not candidates or not mod_parts:
        return None
    matched = [
        cand
        for cand in candidates
        if len(cand.module_parts) >= len(mod_parts)
        and cand.module_parts[-len(mod_parts) :] == mod_parts
    ]
    return matched[0] if len(matched) == 1 else None
