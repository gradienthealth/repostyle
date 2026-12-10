"""Visibility rules: public names that only their own module or tests use.

These rules reason across the whole package: they catalog each module's
top-level public `def`, `class`, and `UPPER_CASE` constant and every module's
references. RS029 flags a public name used only inside its own module, which
leaked public scope and should carry a leading underscore. RS077 flags a public
name in production code that only tests reference, which is code kept alive by
its own tests.

The public surface a repo declares is the authoritative contract, so a name is
left alone when a public module (every `__init__.py`, plus any `public-modules`
glob) defines it, imports it, or lists it in `__all__`, when a public module
re-exports it through a star import, when it is a `[project.scripts]` entry
point, or when the `public-names` / `public-decorators` escape hatches name it.
An `__all__` in any other module does not count: in an application it lists a
module's names for its siblings rather than an API for outside callers, and
honoring it would hide every helper it lists. A library whose API lives in leaf
modules names them in `public-modules`. Cross-module reference detection errs
toward counting a use, so the rules under- rather than over-report.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

from repostyle._shared import is_test_file
from repostyle.rules._violation import (
    RS_SHOULD_BE_PRIVATE,
    RS_TEST_ONLY_NAME,
    Violation,
)
from repostyle.rules.structure._visibility_index import (
    ModuleFacts,
    build_index,
    is_imported,
)


def check_should_be_private(
    files: Sequence[tuple[Path, str]],
) -> Iterator[tuple[Path, Violation]]:
    """Flags a public top-level name used only within its own module.

    A `def`, `class`, or `UPPER_CASE` constant fires only when it is loaded
    inside its defining module yet referenced by no other first-party module,
    tests included, and absent from the declared public surface. A name used
    nowhere is dead code, not an internal-only name, and is left to a different
    tool.

    A name that reaches callers without being named by them is public too. That
    is an exception class, which propagates out of the module and shows in
    tracebacks, `except` clauses, and logged error types; and a type that a
    public definition's signature mentions, since callers receive and pass its
    instances. A definition is public when another module references it, it is
    on the declared surface, or it is an exception class, and a type a public
    signature mentions extends the surface with its own signature in turn.
    """
    package = build_index(files)
    if package is None:
        return
    for module in package.modules:
        own = {module.path}
        candidates = list(package.candidates(module))
        local = {
            name
            for name, _, _, _ in candidates
            if package.referencing.get(name, own) == own
        }
        public = {name for name, _, _, _ in module.public_defs} - local
        public |= module.signature.exceptions
        escaping = _signature_closure(public, module)
        for name, line, col, _ in candidates:
            if name not in local or name not in module.name_loads or name in escaping:
                continue
            yield (
                module.path,
                Violation(
                    line,
                    col,
                    RS_SHOULD_BE_PRIVATE,
                    f"'{name}' is public but used only within its own module; "
                    + "prefix it with '_' to mark it internal, or re-export it "
                    + "from a public module if it is part of the package's API",
                ),
            )


def check_test_only_name(
    files: Sequence[tuple[Path, str]],
) -> Iterator[tuple[Path, Violation]]:
    """Flags a public production name that only tests reference.

    A `def`, `class`, or `UPPER_CASE` constant in a non-test module fires when
    its own module never loads it, no other non-test module references it, and
    at least one test module does. The tests are then its only callers, so it
    is not production code: delete it with those tests, or move it into test
    support when tests need it.

    A decorated definition is skipped, since a decorator can register it with a
    framework that calls it (a CLI command, a route, a task) without naming it
    anywhere. The defining module must itself be imported by some non-test
    module. A module that no production code imports is loaded by a framework
    by path or name (a migration's `upgrade`, a deployed function's entry
    point) or is test data kept beside the source, so its names are left alone.
    The declared public surface is exempt as for RS029, so a library keeps a
    tested API by naming its modules in `public-modules`.
    """
    package = build_index(files)
    if package is None:
        return
    imported = _production_imports(package.modules)
    for module in package.modules:
        if is_test_file(module.path) or not is_imported(module.path, imported):
            continue
        for name, line, col, decorators in package.candidates(module):
            if decorators or name in module.name_loads:
                continue
            paths = package.referencing.get(name, frozenset()) - {module.path}
            if not paths or not all(is_test_file(path) for path in paths):
                continue
            yield (
                module.path,
                Violation(
                    line,
                    col,
                    RS_TEST_ONLY_NAME,
                    f"'{name}' is referenced only by tests; delete it with the "
                    + "tests that call it, or move it into test support",
                ),
            )


def _production_imports(modules: Sequence[ModuleFacts]) -> set[tuple[str, ...]]:
    """Collects the modules that some non-test module imports."""
    imported: set[tuple[str, ...]] = set()
    for module in modules:
        if not is_test_file(module.path):
            imported |= module.imported_modules | module.star_imports
    return imported


def _signature_closure(public: set[str], module: ModuleFacts) -> set[str]:
    """Returns `public` and every name its signatures reach, transitively."""
    reached = set(public)
    pending = list(public)
    while pending:
        for name in (
            module.signature.refs.get(pending.pop(), frozenset[str]()) - reached
        ):
            reached.add(name)
            pending.append(name)
    return reached
