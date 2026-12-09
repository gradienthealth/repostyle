"""Module import and file-wide class-name ambiguity scanner for RS079.

Scans every `ClassDef`, `Import`, and `ImportFrom` across all scopes of one
module so any class or module name bound to more than one target anywhere in
the file is marked ambiguous and given no receiver-type evidence.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path

ModuleParts = tuple[str, ...]
SymbolTarget = tuple[str, ModuleParts]


@dataclass(frozen=True)
class ModuleImports:
    """First-party imports and file-wide ambiguity sets for one module."""

    symbols: dict[str, SymbolTarget]
    """Unambiguous first-party symbol imports keyed by bound alias."""
    modules: dict[str, ModuleParts]
    """Unambiguous first-party module imports keyed by bound alias."""
    ambiguous_symbols: frozenset[str]
    """Symbol names bound to more than one target anywhere in the file."""
    ambiguous_modules: frozenset[str]
    """Module aliases bound to more than one target anywhere in the file."""


def collect_imports(
    tree: ast.Module, relative: str, first_party_names: frozenset[str]
) -> ModuleImports:
    """Collects first-party imports and ambiguity sets across `tree`."""
    return _ImportScanner(relative, first_party_names).scan(tree)


@dataclass
class _ImportScanner:
    """Collects all symbol/module bindings in a file to detect ambiguity."""

    relative: str
    first_party_names: frozenset[str]
    symbols: dict[str, SymbolTarget] = field(default_factory=dict)
    modules: dict[str, ModuleParts] = field(default_factory=dict)
    symbol_targets: dict[str, set[SymbolTarget]] = field(default_factory=dict)
    module_targets: dict[str, set[ModuleParts]] = field(default_factory=dict)

    def scan(self, tree: ast.Module) -> ModuleImports:
        """Walks `tree` and returns first-party imports plus ambiguity sets."""
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                loc = (str(node.lineno), str(node.col_offset))
                self.symbol_targets.setdefault(node.name, set()).add(("__class__", loc))
            elif isinstance(node, ast.ImportFrom):
                self._scan_from(node)
            elif isinstance(node, ast.Import):
                self._scan_import(node)
        ambiguous_symbols = frozenset(
            name for name, targets in self.symbol_targets.items() if len(targets) > 1
        )
        ambiguous_modules = frozenset(
            name for name, targets in self.module_targets.items() if len(targets) > 1
        )
        return ModuleImports(
            self.symbols, self.modules, ambiguous_symbols, ambiguous_modules
        )

    def _scan_from(self, node: ast.ImportFrom) -> None:
        """Records every alias of an `ImportFrom` statement."""
        mod_parts = _resolved_from_parts(node, self.relative)
        for alias in node.names:
            bound = alias.asname or alias.name
            target = (alias.name, mod_parts)
            mod_target = (*mod_parts, alias.name)
            self.symbol_targets.setdefault(bound, set()).add(target)
            self.module_targets.setdefault(bound, set()).add(mod_target)
            if bound in self.first_party_names:
                self.symbols[bound] = target
                self.modules[bound] = mod_target

    def _scan_import(self, node: ast.Import) -> None:
        """Records every alias of an `Import` statement."""
        for alias in node.names:
            parts = tuple(alias.name.split("."))
            bound = alias.asname or parts[0]
            target = parts if alias.asname else (parts[0],)
            self.symbol_targets.setdefault(bound, set()).add(("__module__", target))
            self.module_targets.setdefault(bound, set()).add(target)
            if bound in self.first_party_names:
                self.modules[bound] = target


def _resolved_from_parts(node: ast.ImportFrom, relative: str) -> ModuleParts:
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
