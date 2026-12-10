"""Finds and writes the baseline each file of a run is checked against.

A file's baseline sits beside its anchor config file, and its keys are relative
to that file's directory. The anchor depends only on the file, so a file is
checked against the same baseline whichever arguments or batch it arrives in.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping, Sequence
from itertools import product
from pathlib import Path

from repostyle import baseline as baseline_file
from repostyle._shared import find_config_file, find_project_config
from repostyle.baseline import DEFAULT_BASELINE_NAME, Baseline
from repostyle.projects import Project
from repostyle.rules import Violation
from repostyle.runner import (
    PARSE_FAILURE,
    lint_path,
    resolve_baseline_path,
    resolve_rules,
)

type _Findings = Mapping[Path, Sequence[Violation]]
type _Counts = dict[str, dict[str, int]]

_NO_ANCHOR = (
    "no repostyle.toml or pyproject.toml found, so there is nowhere to anchor a "
    + "baseline; run from inside the repo"
)


def write_baselines(
    projects: Iterable[Project],
    package: Mapping[Path, Sequence[Violation]],
    roots: Sequence[Path],
    *,
    should_refresh: bool,
) -> tuple[str, ...]:
    """Writes each project's baseline and describes each file written.

    Every destination is checked and every baseline computed before any is
    written. With `should_refresh`, an existing baseline is refreshed rather
    than replaced, and its entries for files another anchor of the run now owns
    move to that anchor's baseline.

    Raises:
        ValueError: When a file has no config file to anchor its baseline, two
            anchors share a destination, a destination cannot be written, or a
            scanned file does not parse.
    """
    grouped = projects_by_anchor(projects, roots)
    destinations = _destinations(grouped)
    findings = {
        anchor: _baseline_findings(grouped[anchor], package) for anchor in destinations
    }
    existing = {
        anchor: baseline_file.load(path) if should_refresh else None
        for anchor, path in destinations.items()
    }
    planned = {
        anchor: _plan(anchor, grouped[anchor], findings[anchor], previous)
        for anchor, previous in _rehome(existing, findings).items()
    }
    reports: list[str] = []
    for anchor, written in planned.items():
        path = destinations[anchor]
        try:
            baseline_file.save(path, written)
        except OSError as error:
            message = f"cannot write {path}: {error.strerror}"
            raise ValueError(message) from None
        total = sum(
            count for per_rule in written.counts.values() for count in per_rule.values()
        )
        reports.append(
            f"wrote {path} grandfathering {total} finding(s) across "
            + f"{len(written.counts)} file(s)"
        )
    return tuple(reports)


def _destinations(grouped: Mapping[Path | None, object]) -> Mapping[Path, Path]:
    """Returns where each anchor's baseline goes, after checking every one.

    Raises:
        ValueError: When an anchor is missing, two anchors share a destination,
            or a destination's directory is missing or not writable.
    """
    destinations: dict[Path, Path] = {}
    owners: dict[Path, Path] = {}
    for anchor in grouped:
        if anchor is None:
            raise ValueError(_NO_ANCHOR)
        path = resolve_baseline_path(anchor) or anchor.parent / DEFAULT_BASELINE_NAME
        resolved = path.resolve()
        if resolved in owners:
            message = (
                f"{owners[resolved]} and {anchor} both keep their baseline in "
                + f"{path}, so neither was written"
            )
            raise ValueError(message)
        owners[resolved] = anchor
        if not path.parent.is_dir() or not os.access(path.parent, os.W_OK):
            message = f"cannot write {path}: its directory is missing or read-only"
            raise ValueError(message)
        if path.is_dir():
            message = f"cannot write {path}: it is a directory"
            raise ValueError(message)
        destinations[anchor] = path
    return destinations


def _plan(
    anchor: Path,
    members: Iterable[Project],
    findings: _Findings,
    existing: Baseline | None,
) -> Baseline:
    """Returns the baseline to write for one anchor."""
    enabled = resolve_rules(anchor).enabled.union(
        *(member.enabled for member in members)
    )
    current = baseline_file.build(findings, anchor.parent, enabled)
    if existing is None:
        return current
    return baseline_file.refresh(
        existing, current, baseline_file.keys(findings, anchor.parent)
    )


def _rehome(
    existing: Mapping[Path, Baseline | None], findings: Mapping[Path, _Findings]
) -> Mapping[Path, Baseline | None]:
    """Moves each existing entry for a file another anchor scanned to it.

    A moved entry is rekeyed from its new anchor's directory and carries its
    old baseline's rules, so a refresh still caps it at the old count. An
    anchor's own entry for a file wins over a moved one.
    """
    counts = {
        anchor: {} if base is None else base.counts for anchor, base in existing.items()
    }
    rules = {
        anchor: frozenset[str]() if base is None else base.rules
        for anchor, base in existing.items()
    }
    for (source, base), target in product(existing.items(), findings):
        if base is None or target == source:
            continue
        counts[source], moved = _split(
            counts[source], source.parent, target.parent, findings[target]
        )
        if moved:
            counts[target] = moved | counts[target]
            rules[target] |= base.rules
    return {
        anchor: None
        if base is None and not counts[anchor]
        else Baseline(rules[anchor], counts[anchor])
        for anchor, base in existing.items()
    }


def _split(
    counts: _Counts, source_root: Path, target_root: Path, scanned: Iterable[Path]
) -> tuple[_Counts, _Counts]:
    """Splits off the entries for `scanned` files, rekeyed to `target_root`.

    Returns:
        The entries left under `source_root`, and the split-off entries.
    """
    rekeyed = {
        baseline_file.key(path, source_root): baseline_file.key(path, target_root)
        for path in scanned
    }
    remaining = {
        file: per_rule for file, per_rule in counts.items() if file not in rekeyed
    }
    moved = {
        rekeyed[file]: per_rule for file, per_rule in counts.items() if file in rekeyed
    }
    return remaining, moved


def projects_by_anchor(
    projects: Iterable[Project], roots: Sequence[Path]
) -> Mapping[Path | None, tuple[Project, ...]]:
    """Groups each project's files by their baseline's anchor config file.

    A project whose files have different anchors is split into one project per
    anchor. Each path argument's own anchor is included even when the argument
    holds no files, so its opt-out and baseline still count.
    """
    grouped: dict[Path | None, list[Project]] = {}
    for project in projects:
        split: dict[Path | None, list[Path]] = {}
        for path in project.paths:
            split.setdefault(baseline_anchor(project, path), []).append(path)
        for anchor, paths in split.items():
            grouped.setdefault(anchor, []).append(project._replace(paths=tuple(paths)))
    for root in roots:
        _ = grouped.setdefault(find_project_config(root) or find_config_file(root), [])
    return {anchor: tuple(members) for anchor, members in grouped.items()}


def baseline_anchor(project: Project, path: Path) -> Path | None:
    """Returns the config file the baseline for `path` sits beside.

    It is the project's config file, or for a file with no repostyle settings
    above it, the nearest config file of any kind above the file itself. The
    baseline's keys are relative to its directory.
    """
    return project.config or find_config_file(path)


def _baseline_findings(
    projects: Iterable[Project],
    package: Mapping[Path, Sequence[Violation]],
) -> Mapping[Path, Sequence[Violation]]:
    """Returns every finding a baseline over `projects` would record, by path.

    Raises:
        ValueError: A file does not parse, so its rule findings are unknown and
            recording none would erase its grandfathered counts.
    """
    findings = {
        path: sorted(
            set(lint_path(path, project.enabled)) | set(package.get(path.resolve(), []))
        )
        for project in projects
        for path in project.paths
    }
    unparsed = [
        str(path)
        for path, violations in findings.items()
        if any(violation.rule == PARSE_FAILURE for violation in violations)
    ]
    if unparsed:
        message = f"{', '.join(unparsed)} does not parse, so no baseline was written"
        raise ValueError(message)
    return findings
