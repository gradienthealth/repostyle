"""Grandfathers a repo's pre-existing findings so only new ones fail.

A repo adopting a rule inherits whatever its tree already violates. Severity
cannot separate that backlog from new work -- a rule left advisory is
unenforced everywhere, and one promoted to error fails on the first commit that
touches an old file. The baseline separates them by record instead: a file
records how many findings of each rule the tree already had, and a run reports
only the findings above that count.

The record is a count per file per rule, never a line number, so an edit that
moves a finding does not resurrect it and a stale baseline never has to be
regenerated for churn alone. Removing a finding lowers the count on the next
refresh, which is the ratchet: the backlog only shrinks.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from pathlib import Path
from typing import Final, NamedTuple

from repostyle._config_values import is_object_list, is_str_mapping
from repostyle.rules import ALL_RULE_IDS, Violation

DEFAULT_BASELINE_NAME: Final = ".repostyle-baseline.json"

_SCHEMA = 1


class Baseline(NamedTuple):
    """A tree's grandfathered findings, counted per file per rule."""

    rules: frozenset[str]
    """The rule set the baseline was built against.

    A later refresh uses it to tell a rule that did not exist then from one
    whose findings are new.
    """
    counts: dict[str, dict[str, int]]
    """Findings per repo-root-relative POSIX path and rule id when written."""


def load(path: Path) -> Baseline | None:
    """Reads a baseline file, returning `None` when it cannot be used.

    A missing, unreadable, or malformed file is tolerated rather than raising,
    so a run with no baseline behaves as if nothing were grandfathered.

    Returns:
        The recorded baseline, or `None` when the file is missing, unreadable,
        or malformed. The caller separates the two cases by checking whether
        the path exists.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not is_str_mapping(data) or data.get("schema") != _SCHEMA:
        return None
    rules = data.get("rules")
    counts = data.get("counts")
    if not is_object_list(rules) or not is_str_mapping(counts):
        return None
    return Baseline(
        rules=frozenset(str(rule) for rule in rules),
        counts={
            str(file): {
                str(rule): int(count)
                for rule, count in per_rule.items()
                if isinstance(count, int) and count > 0
            }
            for file, per_rule in counts.items()
            if is_str_mapping(per_rule)
        },
    )


def save(path: Path, baseline: Baseline) -> None:
    """Writes a baseline file, sorted so a refresh produces a readable diff.

    The JSON goes to a temporary file beside the resolved destination, which
    then replaces it, so a failed write leaves the old file whole, a symlink
    stays a symlink, and the file keeps its mode.
    """
    payload = {
        "schema": _SCHEMA,
        "rules": sorted(baseline.rules),
        "counts": {
            file: dict(sorted(baseline.counts[file].items()))
            for file in sorted(baseline.counts)
            if baseline.counts[file]
        },
    }
    target = path.resolve()
    file = tempfile.NamedTemporaryFile(  # noqa: SIM115 -- closed before replace
        "w",
        encoding="utf-8",
        dir=target.parent,
        prefix=f".{target.name}.",
        suffix=".tmp",
        delete=False,
    )
    temporary = Path(file.name)
    try:
        with file:
            _ = file.write(json.dumps(payload, indent=2) + "\n")
        if target.exists():
            shutil.copymode(target, temporary)
        else:
            temporary.chmod(0o666 & ~_umask())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def _umask() -> int:
    """Returns the process umask, which can only be read by setting it."""
    mask = os.umask(0)
    _ = os.umask(mask)
    return mask


def build(
    findings: Mapping[Path, Sequence[Violation]], root: Path, rules: frozenset[str]
) -> Baseline:
    """Counts `findings` per file per rule into a fresh baseline."""
    counts: dict[str, dict[str, int]] = {}
    for path, violations in findings.items():
        if not violations:
            continue
        counts[key(path, root)] = dict(
            Counter(violation.rule for violation in violations)
        )
    return Baseline(rules=frozenset(rules), counts=counts)


def keys(findings: Mapping[Path, Sequence[Violation]], root: Path) -> frozenset[str]:
    """Returns the baseline keys for the files a scan covered."""
    return frozenset(key(path, root) for path in findings)


def refresh(
    existing: Baseline, current: Baseline, scanned: AbstractSet[str]
) -> Baseline:
    """Merges a fresh scan into an existing baseline, admitting only new rules.

    A count drops to whatever the tree now holds, so fixing a finding retires
    its slot permanently. A count rises only for a rule absent from the rule
    set of `existing` -- a rule the linter gained since the baseline was
    written, whose backlog was never anyone's regression. A rule the baseline
    already knew keeps its old ceiling, so new code cannot grandfather itself
    by refreshing.

    Args:
        existing: The baseline on disk.
        current: A fresh count of the files the run scanned.
        scanned: The keys the run covered. A file the run did not reach keeps
            its recorded counts, so refreshing part of a tree does not strip
            the rest of its grandfathering and redden the next whole-tree run.
    """
    merged = {
        file: dict(counts)
        for file, counts in existing.counts.items()
        if file not in scanned
    }
    for file in scanned:
        was = existing.counts.get(file, {})
        now = current.counts.get(file, {})
        per_rule = {}
        for rule, count in now.items():
            ceiling = count if rule not in existing.rules else was.get(rule, 0)
            allowed = min(count, ceiling)
            if allowed > 0:
                per_rule[rule] = allowed
        if per_rule:
            merged[file] = per_rule
    return Baseline(rules=existing.rules | current.rules, counts=merged)


def filter_baselined(
    path: Path, violations: Sequence[Violation], baseline: Baseline, root: Path
) -> Sequence[Violation]:
    """Drops each path's grandfathered findings, keeping the excess.

    Only a registered rule is grandfathered, so a finding that names no rule,
    such as a file that does not parse, always stays.

    Within one rule the findings kept are the last ones in file order. Which
    specific finding survives is arbitrary -- the baseline records a count, not
    an identity -- but reporting the tail means an addition at the top of a
    file is not mistaken for the one already grandfathered at the bottom.
    """
    allowance = dict(baseline.counts.get(key(path, root), {}))
    kept: list[Violation] = []
    for violation in violations:
        remaining = (
            allowance.get(violation.rule, 0) if violation.rule in ALL_RULE_IDS else 0
        )
        if remaining > 0:
            allowance[violation.rule] = remaining - 1
            continue
        kept.append(violation)
    return kept


def key(path: Path, root: Path) -> str:
    """Returns `path` as a POSIX path relative to `root`, or its resolved name.

    A path outside `root` keeps its absolute form, which no relative key can
    collide with. Recording and matching agree on that form, so such a file is
    grandfathered like any other, but its key does not survive moving the repo.
    """
    resolved = path.resolve()
    try:
        return resolved.relative_to(root.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()
