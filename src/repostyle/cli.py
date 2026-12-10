"""Console-script entry point invoked by the pre-commit hook."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from repostyle import baseline as baseline_file
from repostyle._cli_args import parse_args, parse_explain_args
from repostyle.baseline import Baseline
from repostyle.changed_lines import DiffScope, resolve_diff_base
from repostyle.explain import discovery_hint, explain_rule
from repostyle.project_baselines import (
    baseline_anchor,
    projects_by_anchor,
    write_baselines,
)
from repostyle.projects import Project, lint_projects, resolve_projects
from repostyle.rules import (
    ALL_RULE_IDS,
    Severity,
    Violation,
    has_guidance,
    severity_of,
)
from repostyle.runner import (
    baseline_opted_out,
    expand_paths,
    fix_path,
    lint_path,
    resolve_baseline_path,
)


def main(argv: list[str] | None = None) -> int:
    """Lints the given paths, or explains a rule, and returns the exit code.

    Dispatches to the `explain` subcommand when it leads the arguments;
    otherwise lints. Linting returns 2 when a path does not exist, the rule set
    cannot be resolved, or a baseline write is refused; 1 when an
    error-severity finding remains or a file was fixed; and 0 otherwise.
    `explain` returns 2 for an unknown id and 0 otherwise.
    """
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "explain":
        return _run_explain(args[1:])
    return _run_lint(args)


def _run_explain(argv: list[str]) -> int:
    """Prints the explanation card for each named rule, or every rule.

    Returns 2 when any named id is unknown, after printing the cards for the
    ids that resolve.
    """
    parser, options = parse_explain_args(argv)
    if options.all:
        rule_ids = sorted(ALL_RULE_IDS)
    elif options.rules:
        rule_ids = options.rules
    else:
        parser.error("specify a rule id (e.g. RS010) or --all")
    resolved = [(rule_id, explain_rule(rule_id)) for rule_id in rule_ids]
    cards = [card for _, card in resolved if card is not None]
    unknown = [rule_id for rule_id, card in resolved if card is None]
    if cards:
        print("\n\n".join(cards))
    for rule_id in unknown:
        print(f"repostyle: unknown rule id {rule_id}", file=sys.stderr)
    return 2 if unknown else 0


_DIFF_DEPRECATED = (
    "repostyle: --diff is deprecated and will be removed in a later release; "
    + "record the backlog with --write-baseline instead"
)

_UNRESOLVED_BASE = (
    "repostyle: --diff cannot resolve {ref}; fetch the default branch "
    + "(actions/checkout with fetch-depth: 0), name a ref with --diff-base, or "
    + "drop --diff to lint whole files"
)


_OPTED_OUT = (
    "repostyle: `[tool.repostyle] baseline = false` opts a project this run "
    + "covers out of a baseline, so none was written; fix the findings instead"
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


class _Scope(NamedTuple):
    """The files a run covers and the rules it runs over them."""

    roots: list[Path]
    """The path arguments as given; the first locates the diff base."""
    paths: Sequence[Path]
    """The path arguments with each directory expanded to its files."""
    projects: tuple[Project, ...]
    """The expanded files grouped by config root, each with its own rules."""
    package: Mapping[Path, Sequence[Violation]]
    """The projects' whole-package findings, keyed by resolved path."""


def _run_lint(argv: list[str]) -> int:
    """Resolves the rule set, optionally fixes, and reports each path.

    A directory argument is expanded to the lintable files beneath it before
    reporting, so a directory recurses instead of silently linting nothing.
    Each file is linted, promoted, and package-scanned with its own project's
    settings and baseline, and reported in expansion order. The diff base comes
    from the first argument's repository.
    """
    options = parse_args(argv)
    scope = _resolve_scope(options)
    if scope is None:
        return 2
    if options.write_baseline or options.update_baseline:
        try:
            reports = write_baselines(
                scope.projects,
                scope.package,
                scope.roots,
                should_refresh=options.update_baseline,
            )
        except ValueError as error:
            print(f"repostyle: {error}", file=sys.stderr)
            return 2
        for line in reports:
            print(f"repostyle: {line}", file=sys.stderr)
        return 0
    reporting = _resolve_reporting(options, scope)
    if reporting is None:
        return 2
    failed = False
    fixed: list[Path] = []
    fired: set[str] = set()
    tolerated = 0
    project_of = {path: project for project in scope.projects for path in project.paths}
    for path in scope.paths:
        project = project_of[path]
        if options.fix and fix_path(path, project.enabled):
            fixed.append(path)
        extra = scope.package.get(path.resolve(), [])
        report = _report_path(path, project, reporting, extra)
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
    extra: Sequence[Violation],
) -> _PathReport:
    """Prints a path's findings and reports what they came to.

    `extra` carries whole-package findings already scoped to this path, merged
    with the per-file findings before the diff and baseline filters run. A rule
    in `project.promoted` prints and fails as an error whatever its default
    severity.
    """
    violations = sorted(set(lint_path(path, project.enabled)) | set(extra))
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


def _resolve_reporting(options: argparse.Namespace, scope: _Scope) -> _Reporting | None:
    """Resolves the diff base and baseline a reporting pass needs.

    Returns `None` after explaining the problem on stderr when `--diff` was
    asked for and no base commit resolves, so the caller can exit rather than
    report against a scope it could not establish.
    """
    diff_base = None
    if options.diff:
        print(_DIFF_DEPRECATED, file=sys.stderr)
        start = scope.roots[0] if scope.roots else Path.cwd()
        diff_base = resolve_diff_base(start, options.diff_base)
        if diff_base is None:
            named = options.diff_base or "the default branch"
            print(_UNRESOLVED_BASE.format(ref=named), file=sys.stderr)
            return None
    return _Reporting(
        diff_scope=None if diff_base is None else DiffScope(diff_base),
        baselines={
            anchor: _load_baseline(options, anchor)
            for anchor in projects_by_anchor(scope.projects, scope.roots)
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


def _resolve_scope(options: argparse.Namespace) -> _Scope | None:
    """Resolves the files to lint and the rules to lint them with.

    Returns `None` after reporting the problem on stderr when a path argument
    does not exist or any config the run consults cannot be read or holds an
    invalid setting, so neither is mistaken for a clean run, and when a project
    the run covers opted out of a baseline refuses to write one, before any
    package scan. Writing a baseline with no path argument scans the working
    directory, since a baseline covers a tree rather than a file list.
    """
    missing = [path for path in options.paths if not path.exists()]
    if missing:
        listed = ", ".join(str(path) for path in missing)
        print(f"repostyle: no such path: {listed}", file=sys.stderr)
        return None
    writing = options.write_baseline or options.update_baseline
    roots = options.paths or ([Path.cwd()] if writing else [])
    try:
        paths = expand_paths(roots)
        projects = resolve_projects(paths, roots)
        if writing and any(
            map(baseline_opted_out, projects_by_anchor(projects, roots))
        ):
            print(_OPTED_OUT, file=sys.stderr)
            return None
        package = lint_projects(projects)
    except ValueError as error:
        print(f"repostyle: {error}", file=sys.stderr)
        return None
    if options.warnings_as_errors is not None:
        promoted = (
            frozenset(ALL_RULE_IDS) if options.warnings_as_errors else frozenset[str]()
        )
        projects = tuple(project._replace(promoted=promoted) for project in projects)
    return _Scope(roots=roots, paths=paths, projects=projects, package=package)


if __name__ == "__main__":
    sys.exit(main())
