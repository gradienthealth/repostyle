"""Finds and writes the baseline each file of a run is checked against.

A file's baseline sits beside its anchor config file, and its keys are relative
to that file's directory. The anchor depends only on the file, so a file is
checked against the same baseline whichever arguments or batch it arrives in.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

from repostyle import baseline as baseline_file
from repostyle._shared import find_config_file, find_project_config
from repostyle.baseline import DEFAULT_BASELINE_NAME
from repostyle.projects import Project
from repostyle.rules import Violation
from repostyle.runner import (
    PARSE_FAILURE,
    lint_path,
    resolve_baseline_path,
    resolve_rules,
)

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

    Every baseline is computed before any is written, so a failure writes none.
    With `should_refresh`, an existing baseline is refreshed rather than
    replaced.

    Raises:
        ValueError: When a file has no config file to anchor its baseline, or a
            scanned file does not parse.
    """
    planned: list[tuple[Path, baseline_file.Baseline]] = []
    for anchor, members in projects_by_anchor(projects, roots).items():
        if anchor is None:
            raise ValueError(_NO_ANCHOR)
        path = resolve_baseline_path(anchor) or anchor.parent / DEFAULT_BASELINE_NAME
        findings = _baseline_findings(members, package)
        enabled = resolve_rules(anchor).enabled.union(
            *(member.enabled for member in members)
        )
        current = baseline_file.build(findings, anchor.parent, enabled)
        existing = baseline_file.load(path) if path.is_file() else None
        written = (
            baseline_file.refresh(
                existing, current, baseline_file.keys(findings, anchor.parent)
            )
            if should_refresh and existing is not None
            else current
        )
        planned.append((path, written))
    reports: list[str] = []
    for path, written in planned:
        baseline_file.save(path, written)
        total = sum(
            count for per_rule in written.counts.values() for count in per_rule.values()
        )
        reports.append(
            f"wrote {path} grandfathering {total} finding(s) across "
            + f"{len(written.counts)} file(s)"
        )
    return tuple(reports)


def projects_by_anchor(
    projects: Iterable[Project], roots: Sequence[Path]
) -> Mapping[Path | None, tuple[Project, ...]]:
    """Groups each project's files by their baseline's anchor config file.

    A project whose files have different anchors is split into one project per
    anchor. A run that found no files still answers for its first argument's
    project, so writing a baseline over an empty tree records that project's
    rules.
    """
    grouped: dict[Path | None, list[Project]] = {}
    for project in projects:
        split: dict[Path | None, list[Path]] = {}
        for path in project.paths:
            split.setdefault(baseline_anchor(project, path), []).append(path)
        for anchor, paths in split.items():
            grouped.setdefault(anchor, []).append(project._replace(paths=tuple(paths)))
    if not grouped and roots:
        first = roots[0]
        grouped[find_project_config(first) or find_config_file(first)] = []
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
