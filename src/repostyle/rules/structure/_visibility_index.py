"""The package-wide index the visibility rules read.

It catalogs each module's top-level public `def`, `class`, and `UPPER_CASE`
constant, the names and modules it imports, and the identifiers it references,
then derives the public surface the package declares. Only a public module, a
package `__init__.py` or a `public-modules` glob, contributes its `__all__`; a
module that a public module star-imports contributes its own.

The entry points, public decorators, public modules, and public names a project
configures are read from its `pyproject.toml`.
"""

import ast
import re
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path

from repostyle._ast_helpers import ScopeDefNode, walk_tree
from repostyle._config_files import (
    cache_by_file,
    find_config_file,
    read_toml_text,
    repostyle_table,
)
from repostyle._config_values import is_object_list, is_str_mapping
from repostyle._paths import relative_to_pyproject
from repostyle._python_source import parse_python
from repostyle._scan import scan_cached
from repostyle.rules.structure._signature_facts import SignatureFacts, signature_facts


def build_index(files: Sequence[tuple[Path, str]]) -> _VisibilityIndex | None:
    """Builds the package index, or `None` when no file parses.

    Within a scan both visibility rules share a single build. Readers must
    leave it unchanged.
    """
    return _build_index(tuple(files))


@scan_cached
def _build_index(files: tuple[tuple[Path, str], ...]) -> _VisibilityIndex | None:
    modules = [
        facts
        for path, source in files
        if (facts := _module_facts(path, source)) is not None
    ]
    if not modules:
        return None
    anchor = files[0][0]
    return _VisibilityIndex(
        modules=tuple(modules),
        public=frozenset(_public_surface(modules, anchor)),
        decorators=_public_decorators(anchor),
        referencing=_referencing_paths(modules),
    )


_PublicDef = tuple[str, int, int, frozenset[str]]


_ModuleKey = tuple[str, ...]


_CONSTANT_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")


@dataclass
class ModuleFacts:
    """What one module contributes to the package-wide visibility pass."""

    path: Path
    """The module's source path."""
    is_public: bool
    """Whether the module itself is a public surface that re-exports names."""
    public_defs: list[_PublicDef] = field(default_factory=list[_PublicDef])
    """Top-level public `def`, `class`, and constant definitions."""
    exported: set[str] = field(default_factory=set[str])
    """Names this module declares in `__all__`."""
    imported: set[str] = field(default_factory=set[str])
    """Names this module binds through an import (its re-export candidates)."""
    imported_modules: set[_ModuleKey] = field(default_factory=set[_ModuleKey])
    """Dotted names of the modules this module imports, split into parts."""
    star_imports: set[_ModuleKey] = field(default_factory=set[_ModuleKey])
    """Dotted names of the modules this module star-imports."""
    name_loads: set[str] = field(default_factory=set[str])
    """Identifiers this module loads by name, a precise local-use signal."""
    broad_refs: set[str] = field(default_factory=set[str])
    """Identifiers this module mentions, a generous cross-module signal."""
    signature: SignatureFacts = field(default_factory=SignatureFacts)
    """What the module's definitions show callers beyond their own names."""

    def collect_definitions(self, tree: ast.Module) -> None:
        """Records top-level public defs and `__all__` exports from `tree`."""
        constants: set[str] = set()
        for node in tree.body:
            if isinstance(node, ScopeDefNode) and not node.name.startswith("_"):
                self.public_defs.append(
                    (
                        node.name,
                        node.lineno,
                        node.col_offset + 1,
                        _decorator_names(node),
                    )
                )
            for target in _constant_targets(node):
                if target.id not in constants:
                    constants.add(target.id)
                    self.public_defs.append(
                        (target.id, target.lineno, target.col_offset + 1, frozenset())
                    )
            self.exported |= _exported_names(node)

    def collect_references(self, tree: ast.AST) -> None:
        """Records imports, name loads, and broad references across `tree`."""
        for node in walk_tree(tree):
            if isinstance(node, ast.Import | ast.ImportFrom):
                self.imported |= _bound_import_names(node)
                self._collect_imported_modules(node)
            elif isinstance(node, ast.Name):
                self.broad_refs.add(node.id)
                if isinstance(node.ctx, ast.Load):
                    self.name_loads.add(node.id)
            elif isinstance(node, ast.Attribute):
                self.broad_refs.add(node.attr)

    def _collect_imported_modules(self, node: ast.Import | ast.ImportFrom) -> None:
        """Records the modules an import names, resolving a relative import.

        `from pkg import name` records both `pkg` and `pkg.name`, since `name`
        may be a submodule.
        """
        if isinstance(node, ast.Import):
            self.imported_modules |= {
                tuple(alias.name.split(".")) for alias in node.names
            }
            return
        base: _ModuleKey = ()
        if node.level:
            parts = self.path.parent.parts
            base = parts[: len(parts) - node.level + 1]
        module = base + (tuple(node.module.split(".")) if node.module else ())
        if not module:
            return
        self.imported_modules.add(module)
        for alias in node.names:
            if alias.name == "*":
                self.star_imports.add(module)
            else:
                self.imported_modules.add((*module, alias.name))


@dataclass(frozen=True)
class _VisibilityIndex:
    """The package-wide facts both visibility rules read."""

    modules: tuple[ModuleFacts, ...]
    """Every parseable module in the package."""
    public: frozenset[str]
    """Names on the declared public surface."""
    decorators: frozenset[str]
    """Decorators that mark a definition public."""
    referencing: Mapping[str, frozenset[Path]]
    """Each referenced identifier mapped to the paths of modules using it."""

    def candidates(self, module: ModuleFacts) -> Iterator[_PublicDef]:
        """Yields the definitions of `module` off the public surface."""
        for name, line, col, decorators in module.public_defs:
            if name not in self.public and not decorators & self.decorators:
                yield name, line, col, decorators


def _module_facts(path: Path, source: str) -> ModuleFacts | None:
    """Distils one module's defs, exports, imports, and references."""
    tree = parse_python(path, source)
    if tree is None:
        return None
    facts = ModuleFacts(path=path, is_public=_is_public_module(path))
    facts.collect_definitions(tree)
    facts.collect_references(tree)
    facts.signature = signature_facts(tree)
    facts.broad_refs |= facts.imported
    return facts


def _bound_import_names(node: ast.Import | ast.ImportFrom) -> set[str]:
    """Returns the names an import binds into the module namespace."""
    names: set[str] = set()
    for alias in node.names:
        if alias.name == "*":
            continue
        if alias.asname:
            names.add(alias.asname)
        elif isinstance(node, ast.ImportFrom):
            names.add(alias.name)
        else:
            names.add(alias.name.split(".")[0])
    return names


def _constant_targets(node: ast.stmt) -> list[ast.Name]:
    """Returns the `UPPER_CASE` names a module-level assignment binds."""
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, ast.AnnAssign) and node.value is not None:
        targets = [node.target]
    else:
        return []
    return [
        target
        for target in targets
        if isinstance(target, ast.Name) and _CONSTANT_NAME.match(target.id)
    ]


def _decorator_names(
    node: ScopeDefNode,
) -> frozenset[str]:
    """Returns the final attribute name of each decorator on a definition."""
    names: set[str] = set()
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if isinstance(target, ast.Name):
            names.add(target.id)
        elif isinstance(target, ast.Attribute):
            names.add(target.attr)
    return frozenset(names)


def _exported_names(node: ast.stmt) -> set[str]:
    """Returns the string entries of a module-level `__all__` assignment."""
    if isinstance(node, ast.Assign):
        targets: Sequence[ast.expr] = node.targets
        value: ast.expr | None = node.value
    elif isinstance(node, ast.AnnAssign):
        targets = (node.target,)
        value = node.value
    else:
        return set()
    if not any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
        return set()
    if not isinstance(value, ast.List | ast.Tuple):
        return set()
    return {
        element.value
        for element in value.elts
        if isinstance(element, ast.Constant) and isinstance(element.value, str)
    }


def _is_public_module(path: Path) -> bool:
    """Reports whether a module re-exports names as a public surface.

    Every package `__init__.py` is a re-export surface; a repo names any other
    export module through the `public-modules` glob list.
    """
    if path.name == "__init__.py":
        return True
    pyproject = find_config_file(path)
    if pyproject is None:
        return False
    relative = relative_to_pyproject(path, pyproject)
    return any(fnmatch(relative, glob) for glob in _public_modules(pyproject))


def _public_surface(modules: Sequence[ModuleFacts], anchor: Path) -> set[str]:
    """Collects every name the package declares as part of its public API.

    A public module contributes what it defines, imports, and lists in
    `__all__`. So does each module it star-imports, directly or through a chain
    of star imports, limited to its `__all__` when it has one, since that is
    what the star import re-exports.
    """
    public: set[str] = set(_entry_point_names(anchor)) | set(_public_names(anchor))
    star_imported: set[_ModuleKey] = set()
    for module in modules:
        if module.is_public:
            public |= module.exported | module.imported
            public |= {name for name, _, _, _ in module.public_defs}
            star_imported |= module.star_imports
    reached: set[Path] = set()
    while True:
        newly = [
            module
            for module in modules
            if module.path not in reached and is_imported(module.path, star_imported)
        ]
        if not newly:
            return public
        for module in newly:
            reached.add(module.path)
            public |= _star_exported_names(module)
            star_imported |= module.star_imports


def is_imported(path: Path, imported: set[_ModuleKey]) -> bool:
    """Reports whether some import names the module at `path`.

    An import matches when its dotted parts are the tail of the module's path,
    so `pkg.mod` names `src/pkg/mod.py` and `pkg` names `src/pkg/__init__.py`.
    """
    key = _module_key(path)
    return any(key[-len(parts) :] == parts for parts in imported)


def _entry_point_names(anchor: Path) -> tuple[str, ...]:
    """Lists the functions `[project.scripts]` names as entry points.

    The table is read from the `pyproject.toml` in the config file's directory,
    whether repostyle's settings live in that file or in a `repostyle.toml`
    beside it.
    """
    config = find_config_file(anchor)
    if config is None:
        return ()
    pyproject = config.parent / "pyproject.toml"
    project = _load_pyproject(pyproject).get("project")
    if not is_str_mapping(project):
        return ()
    scripts = project.get("scripts")
    if not is_str_mapping(scripts):
        return ()
    return tuple(
        target.rsplit(":", 1)[1].split(".", 1)[0]
        for target in scripts.values()
        if isinstance(target, str) and ":" in target
    )


@cache_by_file
def _load_pyproject(pyproject: Path) -> Mapping[str, object]:
    """Reads `pyproject`, empty when it cannot be read, decoded, or parsed.

    The outcome, empty or not, is cached until the file changes.
    """
    try:
        return read_toml_text(pyproject)
    except OSError:
        return {}
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        return {}


def _module_key(path: Path) -> _ModuleKey:
    """Names the module at `path` by its path parts, without the suffix."""
    if path.name == "__init__.py":
        return path.parent.parts
    return (*path.parent.parts, path.stem)


def _public_decorators(anchor: Path) -> frozenset[str]:
    """Reads the `public-decorators` allowlist from the file's pyproject."""
    pyproject = find_config_file(anchor)
    if pyproject is None:
        return frozenset()
    return frozenset(_string_list(pyproject, key="public-decorators"))


@cache_by_file
def _public_modules(pyproject: Path) -> tuple[str, ...]:
    """Reads the `public-modules` glob list from a pyproject file."""
    return _string_list(pyproject, key="public-modules")


def _public_names(anchor: Path | None) -> tuple[str, ...]:
    """Reads the `public-names` allowlist from the anchor's pyproject."""
    pyproject = find_config_file(anchor) if anchor is not None else None
    return _string_list(pyproject, key="public-names") if pyproject is not None else ()


def _referencing_paths(modules: Sequence[ModuleFacts]) -> dict[str, frozenset[Path]]:
    """Maps each referenced identifier to the paths of the modules using it."""
    referencing: dict[str, set[Path]] = {}
    for module in modules:
        for name in module.broad_refs:
            referencing.setdefault(name, set()).add(module.path)
    return {name: frozenset(paths) for name, paths in referencing.items()}


def _star_exported_names(module: ModuleFacts) -> set[str]:
    """Returns the names `from module import *` binds.

    That is the module's `__all__` when it has one, and otherwise every public
    name it defines or imports.
    """
    if module.exported:
        return set(module.exported)
    return module.imported | {name for name, _, _, _ in module.public_defs}


@cache_by_file
def _string_list(pyproject: Path, key: str) -> tuple[str, ...]:
    """Returns a configured list-of-strings setting, empty when it is unset."""
    value = repostyle_table(pyproject).get(key, [])
    return tuple(str(entry) for entry in value) if is_object_list(value) else ()
