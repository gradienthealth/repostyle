"""Encapsulation rule: a package's internals are reached only from inside it.

A single leading underscore marks a module or name internal to the package that
contains it, so a first-party import that reaches such an internal from outside
its owning package steps over a boundary the author drew on purpose. The
sanctioned way to consume another package's functionality is the public surface
it re-exports from its `__init__`, never a reach into its `_private` members.
This is the enforcement dual of the `should-be-private` rule (RS029): that rule
asks a package to hide what only it uses, this one asks other code to respect
the hiding.

Test modules are held to the same boundary, so a test exercises the public
surface production code uses. Because a test usually sits outside the package
it imports, any package importable from an enclosing directory counts as
first-party there. A repository that sets `private-import-test-globs` checks
only the test modules it matches, and `[]` exempts every test module.

The rule scopes to imports that stay within one distribution -- the target and
the importer share a top-level package -- so it polices a repo's own layering
without flagging a reach into an installed third-party dependency, whose
internals are outside a repo's control. It follows PEP 8's `Public and internal
interfaces`: an interface is internal if any containing namespace is, and other
modules must not rely on indirect access to it except through a package's
documented `__init__` surface.
"""

import ast
from collections.abc import Callable, Iterator
from functools import lru_cache
from pathlib import Path

from repostyle._ast_helpers import walk_tree
from repostyle._config_files import find_config_file, repostyle_table
from repostyle._config_globs import matches_config_glob
from repostyle._python_source import is_test_file, parse_python
from repostyle.rules._violation import RS_PRIVATE_IMPORT, Violation

_TEST_GLOBS_KEY = "private-import-test-globs"


def check_private_import(path: Path, source: str) -> Iterator[Violation]:
    """Flags a first-party import that reaches a package's private internals.

    An import fires when it binds a leading-underscore module or name that
    belongs to a package the importing file does not live inside, since that
    member is internal to its own package and reachable only through the public
    surface that package re-exports. An import that stays within the owning
    package and one crossing into a third-party distribution are left alone. A
    test module is checked against every package importable from its enclosing
    directories up to the config file, not only its own top-level package,
    unless `private-import-test-globs` is set and does not match it.
    """
    is_test = is_test_file(path)
    test_first_party = _test_first_party(path) if is_test else None
    if is_test and test_first_party is None:
        return
    tree = parse_python(path, source)
    if tree is None:
        return
    importer = _dotted_module(path)
    importer_top = importer.split(".", 1)[0]
    is_first_party: Callable[[str], bool] = test_first_party or (
        lambda top: top == importer_top
    )
    for node in walk_tree(tree):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        for dotted in _import_candidates(node, is_first_party):
            owner = _private_owner(dotted, is_first_party)
            if owner is not None and not _is_inside(importer, owner):
                yield _violation(node, dotted, owner)


def _dotted_module(path: Path) -> str:
    """Resolves a file's dotted module name from its enclosing packages.

    The name is the file's path below the highest ancestor that is still a
    package (an `__init__.py`-bearing directory), so a `src/` or other prefix
    above the top package drops away. A file in no package resolves to its bare
    stem.
    """
    resolved = path.resolve()
    packages: list[Path] = []
    directory = resolved.parent
    while (directory / "__init__.py").exists():
        packages.append(directory)
        directory = directory.parent
    if not packages:
        return resolved.stem
    parts = list(resolved.relative_to(packages[-1].parent).parts)
    parts[-1] = parts[-1].removesuffix(".py")
    if parts[-1] == "__init__":
        _ = parts.pop()
    return ".".join(parts)


def _import_candidates(
    node: ast.AST, is_first_party: Callable[[str], bool]
) -> list[str]:
    """Returns the dotted import targets a statement should be tested against.

    A private module is reported once for the whole statement; a public module
    contributes one candidate per name it imports, so a private name pulled
    from a public module is still caught.
    """
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
        if _private_owner(node.module, is_first_party) is not None:
            return [node.module]
        return [f"{node.module}.{alias.name}" for alias in node.names]
    return []


def _test_first_party(path: Path) -> Callable[[str], bool] | None:
    """Returns the first-party predicate for a checked test module, if any.

    Every test module is checked unless `private-import-test-globs` is set to a
    list, in which case only the modules it matches are; an empty list checks
    none. A checked test's first-party roots are the packages and modules
    importable from its directory or any ancestor up to the config file's, or
    up to the filesystem root without one, directly or under `src`.
    """
    config = find_config_file(path)
    table = repostyle_table(config)
    is_scoped = isinstance(table.get(_TEST_GLOBS_KEY), list)
    if is_scoped and not matches_config_glob(path, config, table, _TEST_GLOBS_KEY):
        return None
    directory = path.resolve().parent
    stop = config.resolve().parent if config else Path(directory.anchor)
    return lambda top: _importable_from(top, directory, stop)


@lru_cache(maxsize=1024)
def _importable_from(top: str, directory: Path, stop: Path) -> bool:
    """Reports whether `top` is importable from `directory` or an ancestor.

    Looks in `directory` and each ancestor through `stop`, directly and under a
    `src` folder, for a `top` package with an `__init__.py` or a `top.py`.
    """
    for candidate in (directory, *directory.parents):
        for base in (candidate, candidate / "src"):
            if (base / top / "__init__.py").is_file() or (base / f"{top}.py").is_file():
                return True
        if candidate == stop:
            return False
    return False


def _is_inside(importer: str, owner: str) -> bool:
    """Reports whether the importing module lives within the owning package."""
    return importer == owner or importer.startswith(f"{owner}.")


def _private_owner(dotted: str, is_first_party: Callable[[str], bool]) -> str | None:
    """Returns the package a first-party dotted path is internal to, if any.

    The owner is the dotted prefix before the shallowest single-underscore
    component, the point at which the path enters private scope. A path in
    another top-level distribution, one with no private component, and one
    whose private component is itself the top-level package all return `None`.
    """
    components = dotted.split(".")
    if not is_first_party(components[0]):
        return None
    for index, component in enumerate(components):
        if component.startswith("_") and not component.startswith("__"):
            return ".".join(components[:index]) or None
    return None


def _violation(node: ast.stmt, dotted: str, owner: str) -> Violation:
    """Builds the finding for an import of `dotted` internal to `owner`."""
    return Violation(
        node.lineno,
        node.col_offset + 1,
        RS_PRIVATE_IMPORT,
        f"import of '{dotted}' reaches into '{owner}' internals; import from "
        + "that package's public surface instead of its '_'-private members",
    )
