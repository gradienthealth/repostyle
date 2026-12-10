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


class PreparedReporting(NamedTuple):
    """A reporting pass's settings, or `None` to refuse, and its notices."""

    reporting: Reporting | None
    notices: tuple[str, ...]
    """Messages for stderr, printed once the package scans finish."""


class _PathReport(NamedTuple):
    """What reporting one path produced."""

    has_failure: bool
    fired: set[str]
    tolerated: int
    """Findings that printed as warnings, which the run summary reports."""


def prepare_reporting(
    options: argparse.Namespace, projects: Sequence[Project], roots: list[Path]
) -> PreparedReporting:
    """Resolves the diff base and baselines a reporting pass needs.

    The reporting is `None` when `--diff` was asked for and no base commit
    resolves, so the caller can exit rather than report against a scope it
    could not establish, and the notices then end with the reason.
    """
    notices: list[str] = []
    diff_base = None
    if options.diff:
        notices.append(_DIFF_DEPRECATED)
        start = roots[0] if roots else Path.cwd()
        diff_base = resolve_diff_base(start, options.diff_base)
        if diff_base is None:
            named = options.diff_base or "the default branch"
            notices.append(_UNRESOLVED_BASE.format(ref=named))
            return PreparedReporting(None, tuple(notices))
    baselines: dict[Path | None, Baseline | None] = {}
    for anchor in projects_by_anchor(projects, roots):
        baselines[anchor], notice = _load_baseline(options, anchor)
        if notice is not None:
            notices.append(notice)
    diff_scope = None if diff_base is None else DiffScope(diff_base)
    return PreparedReporting(Reporting(diff_scope, baselines), tuple(notices))


def report_scope(
    options: argparse.Namespace,
    reporting: Reporting,
    projects: Sequence[Project],
    paths: Sequence[Path],
    found: ScopeFindings,
) -> int:
    """Prints each path's findings in expansion order; returns the exit code.

    Each path prints with the promotions and baseline of its project in
    `projects`. Returns 1 when an error-severity finding remains or a file was
    fixed, and 0 otherwise.
    """
    failed = False
    fixed: list[Path] = []
    fired: set[str] = set()
    tolerated = 0
    project_of = {path: project for project in projects for path in project.paths}
    for path in paths:
        result = found.file_result(path)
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


def _load_baseline(
    options: argparse.Namespace, anchor: Path | None
) -> tuple[Baseline | None, str | None]:
    """Reads a project's baseline, or `None` when there is none to apply.

    The second item is a notice for stderr when the baseline is unreadable.
    """
    if options.no_baseline:
        return None, None
    path = resolve_baseline_path(anchor)
    if path is None or not path.is_file():
        return None, None
    loaded = baseline_file.load(path)
    if loaded is None:
        return None, (
            f"repostyle: ignoring unreadable baseline {path}; regenerate it "
            + "with --write-baseline"
        )
    return loaded, None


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
    reporting: Reporting,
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


class Reporting(NamedTuple):
    """Everything reporting a path needs beyond the path and its findings."""

    diff_scope: DiffScope | None
    """The diff `--diff` compares against, or `None` outside a diff run."""
    baselines: Mapping[Path | None, Baseline | None]
    """Each anchor config's loaded baseline, or `None` where there is none."""
