"""First-party class-base index for RS080.

Resolves module-level class inheritance within the repository iteratively up to
depth 32 so RS080 skips methods of classes inheriting from any library or
unresolvable base (other than `object` and verified `Generic`/`Protocol`).
"""

from __future__ import annotations

import ast
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from repostyle.rules.records._class_index import PackageIndex
from repostyle.rules.records._container_annotations import (
    StdlibImports,
    collect_stdlib_imports,
    is_ignored_class_base,
)
from repostyle.rules.records._container_scopes import (
    direct_scope_bindings,
    type_param_names,
)
from repostyle.rules.records._record_annotations import dotted_parts
from repostyle.rules.records._record_imports import (
    ModuleImports,
    ModuleParts,
    collect_imports,
    module_parts,
)

_MAX_INHERITANCE_DEPTH = 32

_ClassKey = tuple[Path, int]


def build_repo_class_index(index: PackageIndex) -> RepoClassIndex:
    """Builds a `RepoClassIndex` from `index` without re-parsing files."""
    by_path: dict[Path, dict[str, ClassEntry]] = {}
    by_name: dict[str, list[ClassEntry]] = {}
    imports: dict[Path, ModuleImports] = {}
    stdlib_imports: dict[Path, StdlibImports] = {}
    for path, tree, relative in index.sources:
        mod_parts = module_parts(relative)
        mod_imports = collect_imports(tree, relative, index.first_party_names[path])
        imports[path] = mod_imports
        module_bound = direct_scope_bindings(tree.body)
        stdlib_imports[path] = collect_stdlib_imports(tree, mod_imports, module_bound)
        path_classes: dict[str, ClassEntry] = {}
        if not mod_imports.has_star_import:
            for node in tree.body:
                if (
                    isinstance(node, ast.ClassDef)
                    and node.name in mod_imports.unique_names
                ):
                    entry = ClassEntry(path, mod_parts, node)
                    path_classes[node.name] = entry
                    by_name.setdefault(node.name, []).append(entry)
        by_path[path] = path_classes
    return RepoClassIndex(
        sources=tuple(index.sources),
        by_path=by_path,
        by_name=by_name,
        imports=imports,
        stdlib_imports=stdlib_imports,
    )


@dataclass
class RepoClassIndex:
    """Indexes first-party classes and verified imports across a package."""

    sources: tuple[tuple[Path, ast.Module, str], ...]
    """Non-test modules reused from `PackageIndex`."""
    by_path: dict[Path, dict[str, ClassEntry]]
    """Unique top-level classes keyed by path and class name."""
    by_name: dict[str, list[ClassEntry]]
    """Unique top-level classes keyed by simple class name."""
    imports: dict[Path, ModuleImports]
    """Module-level first-party import facts keyed by path."""
    stdlib_imports: dict[Path, StdlibImports]
    """Verified module-level stdlib imports keyed by path."""
    _known_bases: dict[_ClassKey, bool] = field(default_factory=dict[_ClassKey, bool])

    def has_only_known_bases(self, start: ClassEntry) -> bool:
        """Reports whether every ancestor of `start` is in-repo or ignored."""
        start_key = (start.path, id(start.node))
        if start_key in self._known_bases:
            return self._known_bases[start_key]
        active: set[_ClassKey] = set()
        pending: list[_BaseFrame] = [_BaseFrame(start, 0, None)]
        while pending:
            entry, depth, resolved_bases = pending.pop()
            key = (entry.path, id(entry.node))
            if resolved_bases is not None:
                active.discard(key)
                self._known_bases[key] = all(
                    self._known_bases.get((base.path, id(base.node)), False)
                    for base in resolved_bases
                )
                continue
            if (
                key in self._known_bases
                or key in active
                or depth > _MAX_INHERITANCE_DEPTH
            ):
                continue
            bases = self._resolve_direct_bases(entry)
            if bases is None or not bases:
                self._known_bases[key] = bases is not None
                continue
            active.add(key)
            pending.append(_BaseFrame(entry, depth, bases))
            pending.extend(_BaseFrame(base, depth + 1, None) for base in bases)
        return self._known_bases.get(start_key, False)

    def _resolve_attribute(self, node: ast.Attribute, path: Path) -> ClassEntry | None:
        """Resolves a module-qualified first-party base class expression."""
        imported = self.imports.get(path)
        if imported is None:
            return None
        prefix = dotted_parts(node.value)
        if not prefix or prefix[0] not in imported.modules:
            return None
        target_parts = imported.modules[prefix[0]] + prefix[1:]
        return _pick_candidate(self.by_name.get(node.attr, ()), target_parts)

    def _resolve_base(self, expr: ast.expr, path: Path) -> ClassEntry | None:
        """Resolves one base expression to a first-party `ClassEntry`."""
        target = expr.value if isinstance(expr, ast.Subscript) else expr
        if isinstance(target, ast.Name):
            return self._resolve_name(target.id, path)
        if isinstance(target, ast.Attribute):
            return self._resolve_attribute(target, path)
        return None

    def _resolve_direct_bases(self, entry: ClassEntry) -> tuple[ClassEntry, ...] | None:
        """Resolves non-ignored bases, or `None` if any base is external."""
        stdlib = self.stdlib_imports.get(entry.path)
        if stdlib is None or stdlib.has_star_import:
            return None
        base_shadowed = type_param_names(entry.node)
        resolved: list[ClassEntry] = []
        for base in entry.node.bases:
            if is_ignored_class_base(base, stdlib, base_shadowed):
                continue
            target = self._resolve_base(base, entry.path)
            if target is None:
                return None
            resolved.append(target)
        return tuple(resolved)

    def _resolve_name(self, name: str, path: Path) -> ClassEntry | None:
        """Resolves a bare class name if uniquely bound in `path`."""
        imported = self.imports.get(path)
        if imported is None or name not in imported.unique_names:
            return None
        local = self.by_path.get(path, {}).get(name)
        if local is not None:
            return local
        if name not in imported.symbols:
            return None
        original, target_parts = imported.symbols[name]
        return _pick_candidate(self.by_name.get(original, ()), target_parts)


@dataclass(frozen=True)
class ClassEntry:
    """One module-level class definition with its module path parts."""

    path: Path
    """The module defining the class."""
    module_parts: ModuleParts
    """Config-relative package and module path segments."""
    node: ast.ClassDef
    """The class AST node."""


class _BaseFrame(NamedTuple):
    """One work item on the iterative base-resolution stack."""

    entry: ClassEntry
    depth: int
    bases: tuple[ClassEntry, ...] | None


def _pick_candidate(
    candidates: Sequence[ClassEntry], target_parts: ModuleParts
) -> ClassEntry | None:
    """Picks the single candidate whose module path matches `target_parts`."""
    if not candidates or not target_parts:
        return None
    matched = [
        cand
        for cand in candidates
        if len(cand.module_parts) >= len(target_parts)
        and cand.module_parts[-len(target_parts) :] == target_parts
    ]
    return matched[0] if len(matched) == 1 else None
