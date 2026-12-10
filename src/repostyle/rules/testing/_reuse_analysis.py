"""Groups test functions by reusable structure."""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from repostyle._shared import (
    find_config_file,
    is_test_file,
    matches_config_glob,
    parse_python,
    repostyle_table,
)
from repostyle.rules.testing._test_reuse_context import (
    ReuseFunction,
    import_context,
    is_fixture,
    unsupported_reuse,
)
from repostyle.rules.testing._test_reuse_keys import (
    function_key,
    without_docstring,
)


def internal_maximal_setup_groups(
    scoped: list[InternalSetupCandidate],
) -> tuple[_SetupGroup, ...]:
    """Returns the longest qualifying prefix for each matching member group."""
    prefix_groups: dict[tuple[object, ...], list[ReuseFunction]] = defaultdict(list)
    for item in scoped:
        for length in range(2, len(item.prefix) + 1):
            candidate = item.prefix[:length]
            if (
                item.first_call_assignment is not None
                and item.first_call_assignment <= length
            ):
                prefix_groups[candidate].append(item.function)
    best: dict[tuple[str, ...], _SetupGroup] = {}
    for prefix, members in prefix_groups.items():
        unique = sorted(
            {member.qualified_name: member for member in members}.values(),
            key=lambda item: item.node.lineno,
        )
        if len(unique) < InternalTEST_REUSE_MINIMUM:
            continue
        member_key = tuple(member.qualified_name for member in unique)
        group = _SetupGroup(len(prefix), tuple(unique))
        if len(prefix) > best.get(member_key, _SetupGroup(0, ())).assignment_count:
            best[member_key] = group
    claimed: set[str] = set()
    selected: list[_SetupGroup] = []
    for group in sorted(
        best.values(),
        key=lambda item: (
            -item.assignment_count,
            -len(item.members),
            tuple(member.qualified_name for member in item.members),
        ),
    ):
        reported = tuple(
            member for member in group.members if member.qualified_name not in claimed
        )
        if not reported:
            continue
        claimed.update(member.qualified_name for member in reported)
        selected.append(_SetupGroup(group.assignment_count, group.members, reported))
    return tuple(selected)


InternalTEST_REUSE_MINIMUM = 3


@dataclass(frozen=True)
class InternalSetupCandidate:
    """Pairs one test with its leading simple-assignment syntax keys."""

    function: ReuseFunction
    prefix: tuple[object, ...]
    first_call_assignment: int | None


@dataclass(frozen=True)
class _SetupGroup:
    """Carries one maximal setup prefix and the tests sharing it."""

    assignment_count: int
    members: tuple[ReuseFunction, ...]
    reported_members: tuple[ReuseFunction, ...] = ()


def internal_shared_helper_candidates(
    files: Sequence[tuple[Path, str]],
) -> Iterator[_SharedHelperCandidate]:
    """Yields each eligible helper beside its category and syntax key."""
    for path, source in files:
        if not internal_is_reuse_test_file(path) or _is_excluded_reuse_file(path):
            continue
        for function in internal_reuse_functions(path, source):
            candidate = _shared_helper_candidate(function)
            if candidate is not None:
                yield candidate


def _is_excluded_reuse_file(path: Path) -> bool:
    """Reports whether config excludes `path` from findings."""
    pyproject = find_config_file(path)
    return matches_config_glob(path, pyproject, repostyle_table(pyproject), "exclude")


def internal_is_reuse_test_file(path: Path) -> bool:
    """Reports whether `path` can define a test or test support code."""
    return path.suffix == ".py" and is_test_file(path)


def internal_reuse_functions(path: Path, source: str) -> tuple[ReuseFunction, ...]:
    """Returns directly reviewable functions with their module context."""
    tree = parse_python(path, source)
    if not isinstance(tree, ast.Module):
        return ()
    context = import_context(tree, path)
    functions: list[ReuseFunction] = []
    for statement in tree.body:
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef):
            functions.append(ReuseFunction(statement, path, "", context))
        elif isinstance(statement, ast.ClassDef):
            functions.extend(
                ReuseFunction(member, path, statement.name, context)
                for member in statement.body
                if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef)
            )
    return tuple(functions)


def _shared_helper_candidate(function: ReuseFunction) -> _SharedHelperCandidate | None:
    """Returns an eligible helper candidate, or `None` outside the boundary."""
    if function.scope or function.node.name.startswith("test_"):
        return None
    body = without_docstring(function.node.body)
    if unsupported_reuse(function) or len(body) < _HELPER_STATEMENT_MINIMUM:
        return None
    fixture = is_fixture(function.node, function.context)
    return _SharedHelperCandidate(
        "fixture" if fixture else "helper",
        function_key(function, should_preserve_parameter_names=fixture),
        function,
    )


_HELPER_STATEMENT_MINIMUM = 3


@dataclass(frozen=True)
class _SharedHelperCandidate:
    """Carries one helper category, syntax key, and source function."""

    category: str
    key: object
    function: ReuseFunction


def internal_test_name_terms(name: str) -> frozenset[str]:
    """Returns the meaningful lowercase words in a test function name."""
    return frozenset(
        term.lower()
        for component in name.removeprefix("test_").split("_")
        for term in _TEST_NAME_TERM.findall(component)
        if term.lower() not in _GENERIC_TEST_NAME_TERMS
    )


_TEST_NAME_TERM = re.compile("[A-Z]+(?=[A-Z][a-z]|\\b)|[A-Z]?[a-z]+|\\d+")

_GENERIC_TEST_NAME_TERMS = frozenset(
    {"checked", "flags", "no", "not", "nothing", "reports", "violation"}
)
