"""Prints a lint run's findings, after the diff and baseline filters."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from repostyle import baseline as baseline_file
from repostyle._parallel import ScopeFindings
from repostyle.baseline import Baseline
from repostyle.changed_lines import DiffScope, resolve_diff_base
from repostyle.explain import discovery_hint
from repostyle.project_baselines import baseline_anchor, projects_by_anchor
from repostyle.projects import Project
from repostyle.rules import Severity, Violation, has_guidance, severity_of
from repostyle.runner import resolve_baseline_path

_DIFF_DEPRECATED = (
    "repostyle: --diff is deprecated and will be removed in a later release; "
    + "record the backlog with --write-baseline instead"
)

_UNRESOLVED_BASE = (
    "repostyle: --diff cannot resolve {ref}; fetch the default branch "
    + "(actions/checkout with fetch-depth: 0), name a ref with --diff-base, or "
    + "drop --diff to lint whole files"
)


class _PathReport(NamedTuple):
    """What reporting one path produced."""

    has_failure: bool
    fired: set[str]
    tolerated: int
    """Findings that printed as warnings, which the run summary reports."""


class _Reporting(NamedTuple):
    """Everything reporting a path needs beyond the path and its findings."""

    diff_scope: DiffScope | None
    """The diff `--diff` compares against, or `None` outside a diff run."""
    baselines: Mapping[Path | None, Baseline | None]
    """Each anchor config's loaded baseline, or `None` where there is none."""


def report_scope(
    options: argparse.Namespace,
    roots: list[Path],
    projects: Sequence[Project],
    paths: Sequence[Path],
    found: ScopeFindings,
) -> int:
    """Prints each path's findings in expansion order; returns the exit code.

    Each path prints with the promotions and baseline of its project in
    `projects`, and the `--diff` base comes from the first of `roots`. Returns
    2 when the `--diff` base does not resolve, 1 when an error-severity finding
    remains or a file was fixed, and 0 otherwise.
    """
    reporting = _resolve_reporting(options, projects, roots)
    if reporting is None:
        return 2
    failed = False
    fixed: list[Path] = []
    fired: set[str] = set()
    tolerated = 0
    project_of = {path: project for project in projects for path in project.paths}
    for path, result in zip(paths, found.files, strict=True):
        if result.is_fixed:
            fixed.append(path)
        extra = found.package.get(path.resolve(), [])
        report = _report_path(
            path, project_of[path], reporting, result.violations, extra
        )
        failed = report.has_failure or failed
        fired |= report.fired
        tolerated += report.tolerated
    _print_run_summary(options, fixed, fired, tolerated)
    return 1 if failed or fixed else 0


def _print_run_summary(
    options: argparse.Namespace,
    fixed: list[Path],
    fired: set[str],
    tolerated: int,
) -> None:
    """Prints what the run rewrote, let through, and can explain, to stderr."""
    if fixed:
        listed = ", ".join(str(path) for path in fixed)
        print(f"repostyle: fixed {listed}; review and re-stage", file=sys.stderr)
    if tolerated:
        print(
            f"repostyle: {tolerated} warning(s) reported without failing the "
            + "run; set `[tool.repostyle] warnings-as-errors = true` to gate on "
            + "all warnings, or add trusted rules to `error`",
            file=sys.stderr,
        )
    if options.no_explain_hint:
        return
    for rule_id in sorted(rule for rule in fired if has_guidance(rule)):
        print(discovery_hint(rule_id), file=sys.stderr)


def _report_path(
    path: Path,
    project: Project,
    reporting: _Reporting,
    own: Sequence[Violation],
    extra: Sequence[Violation],
) -> _PathReport:
    """Prints a path's findings and reports what they came to.

    `own` carries the path's per-file findings and `extra` its whole-package
    findings, merged before the diff and baseline filters run. A rule in
    `project.promoted` prints and fails as an error whatever its default
    severity.
    """
    violations = sorted(set(own) | set(extra))
    if reporting.diff_scope is not None and violations:
        touched = reporting.diff_scope.changed_lines(path)
        if touched is not None:
            violations = [v for v in violations if v.line in touched]
    anchor = baseline_anchor(project, path)
    base = reporting.baselines.get(anchor)
    if base is not None and anchor is not None:
        root = anchor.parent
        violations = list(baseline_file.filter_baselined(path, violations, base, root))
    failed = False
    fired: set[str] = set()
    tolerated = 0
    for line, col, rule, message in violations:
        severity = Severity.ERROR if rule in project.promoted else severity_of(rule)
        print(f"{path}:{line}:{col}: {severity.value}: {rule} {message}")
        failed = failed or severity is Severity.ERROR
        tolerated += severity is Severity.WARNING
        fired.add(rule)
    return _PathReport(failed, fired, tolerated)


def _resolve_reporting(
    options: argparse.Namespace, projects: Sequence[Project], roots: list[Path]
) -> _Reporting | None:
    """Resolves the diff base and baseline a reporting pass needs.

    Returns `None` after explaining the problem on stderr when `--diff` was
    asked for and no base commit resolves, so the caller can exit rather than
    report against a scope it could not establish.
    """
    diff_base = None
    if options.diff:
        print(_DIFF_DEPRECATED, file=sys.stderr)
        start = roots[0] if roots else Path.cwd()
        diff_base = resolve_diff_base(start, options.diff_base)
        if diff_base is None:
            named = options.diff_base or "the default branch"
            print(_UNRESOLVED_BASE.format(ref=named), file=sys.stderr)
            return None
    return _Reporting(
        diff_scope=None if diff_base is None else DiffScope(diff_base),
        baselines={
            anchor: _load_baseline(options, anchor)
            for anchor in projects_by_anchor(projects, roots)
        },
    )


def _load_baseline(options: argparse.Namespace, anchor: Path | None) -> Baseline | None:
    """Reads a project's baseline, or `None` when there is none to apply."""
    if options.no_baseline:
        return None
    path = resolve_baseline_path(anchor)
    if path is None or not path.is_file():
        return None
    loaded = baseline_file.load(path)
    if loaded is None:
        print(
            f"repostyle: ignoring unreadable baseline {path}; regenerate it "
            + "with --write-baseline",
            file=sys.stderr,
        )
    return loaded
