"""Finds and writes the baseline each file of a run is checked against.

A file's baseline sits beside its anchor config file, and its keys are relative
to that file's directory. The anchor depends only on the file, so a file is
checked against the same baseline whichever arguments or batch it arrives in.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from itertools import product
from pathlib import Path
from typing import NamedTuple

from repostyle import baseline as baseline_file
from repostyle._shared import find_config_file, find_project_config
from repostyle.baseline import DEFAULT_BASELINE_NAME, Baseline
from repostyle.projects import Project
from repostyle.rules import Violation
from repostyle.runner import (
    PARSE_FAILURE,
    resolve_baseline_path,
    resolve_rules,
)

type _Findings = Mapping[Path, Sequence[Violation]]

_NO_ANCHOR = (
    "no repostyle.toml or pyproject.toml found, so there is nowhere to anchor a "
    + "baseline; run from inside the repo"
)


class BaselinePlan(NamedTuple):
    """Where each anchor's baseline goes, checked before any file is linted."""

    members: Mapping[Path, tuple[Project, ...]]
    """Each anchor config's projects, split to the files it anchors."""
    destinations: Mapping[Path, Path]
    """Each anchor config's baseline file."""
    existing: Mapping[Path, Baseline | None]
    """Each anchor's baseline to refresh, or `None` to replace it."""


def check_baselines(
    projects: Iterable[Project], roots: Sequence[Path], *, should_refresh: bool
) -> BaselinePlan:
    """Checks every baseline a write over `projects` would touch.

    With `should_refresh`, an existing baseline is read to be refreshed rather
    than replaced.

    Args:
        projects: The files the baselines cover, with each project's rules.
        roots: The path arguments, whose own anchors count even when empty.
        should_refresh: Whether the write refreshes the existing baselines.

    Raises:
        ValueError: When a file has no config file to anchor its baseline, two
            anchors share a destination, a destination cannot be written, or a
            refresh would read a baseline that lists a file another project now
            owns.
    """
    grouped = projects_by_anchor(projects, roots)
    if not grouped:
        raise ValueError(_NO_ANCHOR)
    destinations = _destinations(grouped)
    members = {anchor: grouped[anchor] for anchor in destinations}
    existing = {
        anchor: baseline_file.load(path) if should_refresh else None
        for anchor, path in destinations.items()
    }
    if should_refresh:
        _refuse_moved_files(members, destinations, existing)
        _refuse_abandoned_baselines(members, destinations)
    return BaselinePlan(members, destinations, existing)


def write_baselines(
    plan: BaselinePlan,
    package: _Findings,
    per_file: Callable[[Path], Sequence[Violation]],
) -> tuple[str, ...]:
    """Writes each checked baseline and describes each file written.

    Each anchor's files are linted in turn, through `per_file`, and every
    baseline is computed before any is written.

    Args:
        plan: The checked baselines.
        package: The whole-package findings, keyed by resolved path.
        per_file: Returns a file's per-file findings.

    Raises:
        ValueError: When a scanned file does not parse, which stops the linting
            of later anchors, or a destination cannot be written.
    """
    planned = {
        anchor: _plan(
            anchor,
            plan.members[anchor],
            _baseline_findings(plan.members[anchor], per_file, package),
            base,
        )
        for anchor, base in plan.existing.items()
    }
    reports: list[str] = []
    for anchor, written in planned.items():
        path = plan.destinations[anchor]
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
            a destination's directory is missing or not writable, or the
            destination exists but is not a regular file.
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
        if path.exists() and not path.is_file():
            message = f"cannot write {path}: it is not a regular file"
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


def _refuse_abandoned_baselines(
    grouped: Mapping[Path, Iterable[Project]], destinations: Mapping[Path, Path]
) -> None:
    """Refuses a refresh while a removed project's baseline lists its files.

    A baseline that is some anchor's destination in this run is active, not
    abandoned, so it is never counted.

    Raises:
        ValueError: When such a baseline still lists a scanned file.
    """
    active = frozenset(path.resolve() for path in destinations.values())
    for anchor, members in grouped.items():
        for path in (path for member in members for path in member.paths):
            old = _abandoned_baseline(path, anchor.parent, active)
            if old is not None:
                message = (
                    f"{old} lists {path}, which now belongs to the project "
                    + f"whose baseline is {destinations[anchor]}, so no baseline "
                    + "was written; remove the old file and run "
                    + "`--write-baseline` to re-record the counts"
                )
                raise ValueError(message)


def _abandoned_baseline(
    path: Path, root: Path, active: AbstractSet[Path]
) -> Path | None:
    """Returns a default baseline below `root` that still lists `path`.

    Such a file sat beside a project config that has since been removed, so
    `path` now belongs to the project at `root`.
    """
    resolved = path.resolve()
    top = root.resolve()
    if top not in resolved.parents:
        return None
    for directory in resolved.parents:
        if directory == top:
            return None
        candidate = directory / DEFAULT_BASELINE_NAME
        if candidate.resolve() in active or not candidate.is_file():
            continue
        base = baseline_file.load(candidate)
        if base is not None and baseline_file.key(path, directory) in base.counts:
            return candidate
    return None


def _refuse_moved_files(
    grouped: Mapping[Path, Iterable[Project]],
    destinations: Mapping[Path, Path],
    existing: Mapping[Path, Baseline | None],
) -> None:
    """Refuses a refresh whose baselines list files another project owns.

    Raises:
        ValueError: When a baseline the refresh reads lists a file scanned
            under another anchor.
    """
    for (source, base), (target, members) in product(existing.items(), grouped.items()):
        if base is None or target == source:
            continue
        for path in (path for member in members for path in member.paths):
            if baseline_file.key(path, source.parent) in base.counts:
                message = (
                    f"{destinations[source]} lists {path}, which now belongs to "
                    + f"the project whose baseline is {destinations[target]}, so "
                    + "no baseline was written; run `--write-baseline` to "
                    + "re-record both"
                )
                raise ValueError(message)


def projects_by_anchor(
    projects: Iterable[Project], roots: Sequence[Path]
) -> Mapping[Path | None, tuple[Project, ...]]:
    """Groups each project's files by their baseline's anchor config file.

    A project whose files have different anchors is split into one project per
    anchor. Each path argument's own anchor is included even when the argument
    holds no files, so its opt-out and baseline still count. The `None` anchor
    appears only when a scanned file has no config file above it.
    """
    grouped: dict[Path | None, list[Project]] = {}
    for project in projects:
        split: dict[Path | None, list[Path]] = {}
        for path in project.paths:
            split.setdefault(baseline_anchor(project, path), []).append(path)
        for anchor, paths in split.items():
            grouped.setdefault(anchor, []).append(project._replace(paths=tuple(paths)))
    for root in roots:
        anchor = find_project_config(root) or find_config_file(root)
        if anchor is not None:
            _ = grouped.setdefault(anchor, [])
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
    per_file: Callable[[Path], Sequence[Violation]],
    package: _Findings,
) -> Mapping[Path, Sequence[Violation]]:
    """Returns every finding a baseline over `projects` would record, by path.

    Raises:
        ValueError: A file does not parse, so its rule findings are unknown and
            recording none would erase its grandfathered counts.
    """
    findings = {
        path: sorted(set(per_file(path)) | set(package.get(path.resolve(), [])))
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
