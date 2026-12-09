"""Single-file check signatures and registry entry wrappers.

A single-file check declares only the inputs it inspects: `(path, source)` for
most checks, `path` alone for filename rules, or `source` alone for
language-dispatched checks that need no path. `PathRule` and `SourceRule` tag
the single-input forms in a rule table so `run_rule` dispatches each with only
the argument it declares.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from repostyle.rules._violation import Violation

FileCheck = Callable[[Path, str], Iterator[Violation]]
PathCheck = Callable[[Path], Iterator[Violation]]
SourceCheck = Callable[[str], Iterator[Violation]]


def invoke_check(check: RuleCheck, path: Path, source: str) -> Iterator[Violation]:
    """Runs a registered single-file check with only the inputs it declares."""
    if isinstance(check, PathRule):
        return check.check(path)
    if isinstance(check, SourceRule):
        return check.check(source)
    return check(path, source)


@dataclass(frozen=True)
class PathRule:
    """Registry entry for a check that inspects only a file's path."""

    check: PathCheck


@dataclass(frozen=True)
class SourceRule:
    """Registry entry for a check that inspects only a file's source text."""

    check: SourceCheck


RuleCheck = FileCheck | PathRule | SourceRule
RuleTable = dict[str, tuple[RuleCheck, ...]]
