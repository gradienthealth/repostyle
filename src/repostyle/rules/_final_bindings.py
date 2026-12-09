"""Verified typing import resolution for RS081 and RS040.

Collects verified `typing` / `typing_extensions` imports and recognizes
`Final`, `TypeAlias`, and typing factory calls.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping
from dataclasses import dataclass, field

from repostyle._ast_helpers import parse_annotation_string
from repostyle.rules._final_scopes import (
    module_scope_nodes,
    nested_global_write_counts,
    non_import_bindings,
)

_TYPING_MODULES = frozenset({"typing", "typing_extensions"})
_TYPING_FACTORIES = frozenset(
    {
        "NamedTuple",
        "NewType",
        "ParamSpec",
        "TypeAliasType",
        "TypeVar",
        "TypeVarTuple",
        "TypedDict",
    }
)
_STDLIB_TYPE_MODULES = frozenset(
    {"typing", "typing_extensions", "collections.abc", "types"}
)
_STDLIB_TRACKED_MODULES = frozenset(
    {
        "ast",
        "collections",
        "collections.abc",
        "contextlib",
        "datetime",
        "os",
        "re",
        "types",
        "typing",
        "typing_extensions",
        "weakref",
    }
)
_NON_TYPE_TYPING_NAMES = frozenset({"TYPE_CHECKING"})
_MAX_QUOTE_UNWRAP = 4

_SymbolTarget = tuple[str, str]


@dataclass(frozen=True)
class TypingBindings:
    """Module-scope typing imports and shadowing facts for one Python file."""

    final_names: frozenset[str]
    """Names bound solely to `typing.Final` or `typing_extensions.Final`."""
    type_alias_names: frozenset[str]
    """Names bound solely to `TypeAlias` in `typing` or `typing_extensions`."""
    typing_modules: frozenset[str]
    """Names bound solely to the `typing` or `typing_extensions` module."""
    factory_names: frozenset[str]
    """Names bound solely to a typing factory constructor."""
    stdlib_type_names: frozenset[str]
    """Names imported from stdlib typing modules."""
    stdlib_modules: Mapping[str, str]
    """Module aliases bound to tracked stdlib modules."""
    non_typing_bound: frozenset[str]
    """Names with at least one non-typing binding in module scope."""
    bound_names: frozenset[str]
    """Every name bound anywhere in module scope."""


def collect_typing_bindings(tree: ast.Module) -> TypingBindings:
    """Collects verified typing imports and non-typing bindings in `tree`."""
    acc = _BindingAccumulator()
    for node in module_scope_nodes(tree):
        if isinstance(node, ast.Import):
            acc.record_import(node)
        elif isinstance(node, ast.ImportFrom):
            acc.record_import_from(node)
        else:
            acc.non_typing.update(non_import_bindings(node))
    acc.non_typing.update(nested_global_write_counts(tree.body))
    return acc.freeze()


def is_type_alias_annotation(annotation: ast.expr, bindings: TypingBindings) -> bool:
    """Reports whether `annotation` is a `TypeAlias` marker."""
    unwrapped = _unwrap_string_annotation(annotation)
    if unwrapped is None:
        return False
    if isinstance(unwrapped, ast.Name):
        return unwrapped.id in bindings.type_alias_names or (
            unwrapped.id == "TypeAlias"
            and unwrapped.id not in bindings.non_typing_bound
        )
    if isinstance(unwrapped, ast.Attribute) and isinstance(unwrapped.value, ast.Name):
        return unwrapped.attr == "TypeAlias" and (
            unwrapped.value.id in bindings.typing_modules
            or unwrapped.value.id in _TYPING_MODULES
        )
    return False


def is_typing_factory_call(value: ast.expr, bindings: TypingBindings) -> bool:
    """Reports whether `value` calls a typing factory such as `TypeVar`."""
    if not isinstance(value, ast.Call):
        return False
    func = value.func
    if isinstance(func, ast.Name):
        if func.id in bindings.factory_names:
            return True
        return (
            func.id in _TYPING_FACTORIES or func.id == "namedtuple"
        ) and func.id not in bindings.non_typing_bound
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        if func.attr in _TYPING_FACTORIES and (
            func.value.id in bindings.typing_modules or func.value.id in _TYPING_MODULES
        ):
            return True
        return (
            func.attr == "namedtuple"
            and bindings.stdlib_modules.get(func.value.id) == "collections"
        )
    return False


def unwrap_outer_final(annotation: ast.expr, bindings: TypingBindings) -> ast.expr:
    """Strips one outer `Final[...]` subscript wrapper when present."""
    if isinstance(annotation, ast.Subscript) and is_final_annotation(
        annotation, bindings, is_unimported_allowed=True
    ):
        return annotation.slice
    return annotation


def is_final_annotation(
    annotation: ast.expr,
    bindings: TypingBindings,
    *,
    is_unimported_allowed: bool = False,
) -> bool:
    """Reports whether `annotation` denotes `Final` or `Final[T]`."""
    unwrapped = _unwrap_string_annotation(annotation)
    if unwrapped is None:
        return False
    target = unwrapped.value if isinstance(unwrapped, ast.Subscript) else unwrapped
    if isinstance(target, ast.Name):
        if target.id in bindings.final_names:
            return True
        return (
            is_unimported_allowed
            and target.id == "Final"
            and target.id not in bindings.bound_names
        )
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
        if target.attr != "Final":
            return False
        if target.value.id in bindings.typing_modules:
            return True
        return (
            is_unimported_allowed
            and target.value.id in _TYPING_MODULES
            and target.value.id not in bindings.bound_names
        )
    return False


@dataclass
class _BindingAccumulator:
    """Mutable accumulator for one module's typing and non-typing bindings."""

    typing_symbols: dict[str, set[_SymbolTarget]] = field(default_factory=dict)
    typing_modules: dict[str, set[str]] = field(default_factory=dict)
    stdlib_type_names: set[str] = field(default_factory=set)
    stdlib_modules: dict[str, str] = field(default_factory=dict)
    non_typing: set[str] = field(default_factory=set)
    has_typing_star: bool = False

    def freeze(self) -> TypingBindings:
        """Builds an immutable `TypingBindings` snapshot."""
        bound = (
            set(self.non_typing) | set(self.typing_symbols) | set(self.typing_modules)
        )
        final_names = self._exclusive_names(frozenset({"Final"}))
        if self.has_typing_star and "Final" not in bound:
            final_names |= frozenset({"Final"})
        type_alias_names = self._exclusive_names(frozenset({"TypeAlias"}))
        if self.has_typing_star and "TypeAlias" not in bound:
            type_alias_names |= frozenset({"TypeAlias"})
        factory_names = self._exclusive_names(
            _TYPING_FACTORIES | frozenset({"namedtuple"})
        )
        verified_typing = frozenset(
            name
            for name in self.typing_modules
            if name not in self.non_typing and name not in self.typing_symbols
        )
        verified_stdlib = {
            name: mod
            for name, mod in self.stdlib_modules.items()
            if name not in self.typing_symbols
            and (name not in self.non_typing or mod not in _TYPING_MODULES)
        }
        return TypingBindings(
            final_names=final_names,
            type_alias_names=type_alias_names,
            typing_modules=verified_typing,
            factory_names=factory_names,
            stdlib_type_names=frozenset(self.stdlib_type_names - self.non_typing),
            stdlib_modules=verified_stdlib,
            non_typing_bound=frozenset(self.non_typing),
            bound_names=frozenset(bound),
        )

    def record_import(self, node: ast.Import) -> None:
        """Records module bindings from an `import` statement."""
        for alias in node.names:
            bound = (alias.asname or alias.name).split(".")[0]
            target = alias.name if alias.asname else alias.name.split(".")[0]
            if target in _TYPING_MODULES:
                self.typing_modules.setdefault(bound, set()).add(target)
            else:
                self.non_typing.add(bound)
            if target in _STDLIB_TRACKED_MODULES:
                self.stdlib_modules[bound] = target

    def record_import_from(self, node: ast.ImportFrom) -> None:
        """Records symbol bindings from a `from ... import` statement."""
        module = node.module if node.level == 0 else None
        for alias in node.names:
            self._record_from_alias(module, alias)

    def _exclusive_names(self, originals: frozenset[str]) -> frozenset[str]:
        """Returns names bound solely to one of `originals` in typing."""
        return frozenset(
            name
            for name, targets in self.typing_symbols.items()
            if name not in self.non_typing
            and name not in self.typing_modules
            and targets
            and all(orig in originals for _, orig in targets)
        )

    def _record_from_alias(self, module: str | None, alias: ast.alias) -> None:
        """Records one alias from an absolute or relative `ImportFrom`."""
        if alias.name == "*":
            self.has_typing_star = self.has_typing_star or module in _TYPING_MODULES
            return
        bound = alias.asname or alias.name
        if module in _TYPING_MODULES:
            self.typing_symbols.setdefault(bound, set()).add((module, alias.name))
        elif module == "collections" and alias.name == "namedtuple":
            self.typing_symbols.setdefault(bound, set()).add(
                ("collections", "namedtuple")
            )
        else:
            self.non_typing.add(bound)
        if module in _STDLIB_TYPE_MODULES and alias.name not in _NON_TYPE_TYPING_NAMES:
            self.stdlib_type_names.add(bound)
        if module == "collections" and alias.name == "abc":
            self.stdlib_modules[bound] = "collections.abc"


def _unwrap_string_annotation(node: ast.expr) -> ast.expr | None:
    """Parses stringified annotations up to `_MAX_QUOTE_UNWRAP` times."""
    current: ast.expr | None = node
    for _ in range(_MAX_QUOTE_UNWRAP):
        if not (isinstance(current, ast.Constant) and isinstance(current.value, str)):
            return current
        current = parse_annotation_string(current.value)
        if current is None:
            return None
    return None
