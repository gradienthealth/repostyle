"""First-party record field index and annotation resolver for RS079.

Builds on `PackageIndex` without re-parsing files: resolves inherited dataclass
field lists in MRO order (skipping subclasses with unresolvable bases) and
resolves parameter, local, and iterable type annotations to the record class
they name.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path

from repostyle.rules._class_index import PackageIndex, _annotation_names, _is_dataclass
from repostyle.rules._record_annotations import (
    dotted_parts,
    iterable_element_expr,
    simple_name,
    unwrap_optional,
)

_IGNORED_BASES = frozenset({"Generic", "object"})
_MIN_RECORD_FIELDS = 2
_NON_FIELD_ANNOTATIONS = frozenset({"ClassVar", "InitVar", "KW_ONLY"})

_ClassKey = tuple[Path, str]
_ModuleParts = tuple[str, ...]


@dataclass(frozen=True)
class RecordInfo:
    """One first-party dataclass or `NamedTuple` with its ordered fields."""

    path: Path
    """The module defining the record class."""
    name: str
    """The record class's simple name."""
    fields: tuple[str, ...]
    """Complete ordered field list, including inherited dataclass fields."""


@dataclass(frozen=True)
class TypeBinding:
    """Static type evidence for one variable in scope."""

    record: RecordInfo | None = None
    """The resolved record class when the variable directly holds one."""
    element_record: RecordInfo | None = None
    """The resolved record class when the variable is an iterable of one."""


@dataclass(frozen=True)
class _ModuleImports:
    """First-party symbol and module imports visible in one module."""

    symbols: dict[str, tuple[str, _ModuleParts]]
    modules: dict[str, _ModuleParts]


@dataclass
class RecordIndex:
    """Resolves record classes and type annotations across a package."""

    sources: list[tuple[Path, ast.Module, str]]
    """Non-test modules reused from `PackageIndex`."""
    _by_path: dict[Path, dict[str, _RawClass]]
    _by_name: dict[str, list[_RawClass]]
    _imports: dict[Path, _ModuleImports]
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
    ) -> TypeBinding:
        """Resolves a type annotation to direct or iterable record evidence."""
        unwrapped = unwrap_optional(annotation)
        if unwrapped is None:
            return TypeBinding()
        record = self.resolve_type_expr(unwrapped, path)
        if record is not None:
            return TypeBinding(record=record)
        element = iterable_element_expr(unwrapped)
        if element is None:
            return TypeBinding()
        elem_record = self.resolve_type_expr(unwrap_optional(element), path)
        if elem_record is not None:
            return TypeBinding(element_record=elem_record)
        return TypeBinding()

    def resolve_constructor(self, call: ast.Call, path: Path) -> RecordInfo | None:
        """Resolves a constructor call expression to a record class."""
        return self.resolve_type_expr(call.func, path)

    def resolve_type_expr(
        self, expr: ast.expr | None, path: Path
    ) -> RecordInfo | None:
        """Resolves a class expression in `path` to a `RecordInfo`."""
        raw = self._resolve_raw_class(expr, path)
        if raw is None:
            return None
        return self._records.get((raw.path, raw.node.name))

    def _compute_fields(
        self, raw: _RawClass, visiting: frozenset[_ClassKey]
    ) -> tuple[str, ...] | None:
        """Computes complete field order for a dataclass or `NamedTuple`."""
        node = raw.node
        if _is_named_tuple(node):
            is_valid = all(_is_named_tuple_base(base) for base in node.bases)
            return _own_record_fields(node) if is_valid else None
        if not _is_dataclass(node):
            return None
        inherited = self._inherited_dataclass_fields(raw, visiting)
        if inherited is None:
            return None
        return _merge_field_order(inherited, _own_record_fields(node))

    def _inherited_dataclass_fields(
        self, raw: _RawClass, visiting: frozenset[_ClassKey]
    ) -> tuple[str, ...] | None:
        """Collects dataclass base fields in reverse-base order, or `None`."""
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
            collected = _merge_field_order(collected, base_fields)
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
        """Resolves a bare class name defined in or imported into `path`."""
        local = self._by_path.get(path, {}).get(name)
        if local is not None:
            return local
        imported = self._imports.get(path)
        if imported is None or name not in imported.symbols:
            return None
        original, mod_parts = imported.symbols[name]
        return _pick_candidate(self._by_name.get(original, ()), mod_parts)

    def _resolve_raw_class(
        self, expr: ast.expr | None, path: Path
    ) -> _RawClass | None:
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
    imports: dict[Path, _ModuleImports] = {}
    for path, tree, relative in index.sources:
        mod_parts = _module_parts(relative)
        imports[path] = _collect_imports(tree, relative, index.first_party_names[path])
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
    module_parts: _ModuleParts
    node: ast.ClassDef


def _collect_imports(
    tree: ast.Module, relative: str, first_party_names: frozenset[str]
) -> _ModuleImports:
    """Collects first-party symbol and module imports across `tree`."""
    symbols: dict[str, tuple[str, _ModuleParts]] = {}
    modules: dict[str, _ModuleParts] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            entry = _from_import_entries(node, relative, first_party_names)
            symbols.update(entry.symbols)
            modules.update(entry.modules)
        elif isinstance(node, ast.Import):
            modules.update(_plain_import_entries(node, first_party_names))
    return _ModuleImports(symbols, modules)


def _from_import_entries(
    node: ast.ImportFrom, relative: str, first_party_names: frozenset[str]
) -> _ModuleImports:
    """Extracts first-party symbol and module entries from one `ImportFrom`."""
    mod_parts = _resolved_from_parts(node, relative)
    symbols: dict[str, tuple[str, _ModuleParts]] = {}
    modules: dict[str, _ModuleParts] = {}
    for alias in node.names:
        bound = alias.asname or alias.name
        if bound not in first_party_names:
            continue
        symbols[bound] = (alias.name, mod_parts)
        modules[bound] = (*mod_parts, alias.name)
    return _ModuleImports(symbols, modules)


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


def _merge_field_order(
    existing: tuple[str, ...], additions: tuple[str, ...]
) -> tuple[str, ...]:
    """Appends unseen field names from `additions`, preserving order."""
    seen = set(existing)
    return existing + tuple(name for name in additions if name not in seen)


def _module_parts(relative: str) -> _ModuleParts:
    """Splits a config-relative module path into package/module name parts."""
    parts = Path(relative).with_suffix("").parts
    return parts[:-1] if parts and parts[-1] == "__init__" else parts


def _own_record_fields(node: ast.ClassDef) -> tuple[str, ...]:
    """Returns a class body's own annotated field names in order."""
    return tuple(
        member.target.id
        for member in node.body
        if isinstance(member, ast.AnnAssign)
        and isinstance(member.target, ast.Name)
        and not (_NON_FIELD_ANNOTATIONS & set(_annotation_names(member.annotation)))
    )


def _pick_candidate(
    candidates: tuple[_RawClass, ...] | list[_RawClass], mod_parts: _ModuleParts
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


def _plain_import_entries(
    node: ast.Import, first_party_names: frozenset[str]
) -> dict[str, _ModuleParts]:
    """Extracts first-party module bindings from one `import` statement."""
    modules: dict[str, _ModuleParts] = {}
    for alias in node.names:
        parts = tuple(alias.name.split("."))
        bound = alias.asname or parts[0]
        if bound in first_party_names:
            modules[bound] = parts if alias.asname else (parts[0],)
    return modules


def _resolved_from_parts(node: ast.ImportFrom, relative: str) -> _ModuleParts:
    """Resolves a relative or absolute `from ... import` module to parts."""
    module_parts = tuple(node.module.split(".")) if node.module else ()
    if node.level == 0:
        return module_parts
    parent_parts = Path(relative).parent.parts
    trim = node.level - 1
    if trim > len(parent_parts):
        return module_parts
    base = parent_parts[: len(parent_parts) - trim] if trim else parent_parts
    return (*base, *module_parts)
