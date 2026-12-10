"""Console-script entry point invoked by the pre-commit hook."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from repostyle import baseline as baseline_file
from repostyle._cli_args import parse_args, parse_explain_args
from repostyle._shared import find_config_file
from repostyle.baseline import DEFAULT_BASELINE_NAME, Baseline
from repostyle.changed_lines import DiffScope, resolve_diff_base
from repostyle.explain import discovery_hint, explain_rule
from repostyle.rules import (
    ALL_RULE_IDS,
    Severity,
    Violation,
    has_guidance,
    severity_of,
)
from repostyle.runner import (
    baseline_findings,
    baseline_opted_out,
    expand_paths,
    fix_path,
    lint_package,
    lint_path,
    repo_root,
    resolve_baseline_path,
    resolve_rules_for_paths,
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
    "repostyle: `[tool.repostyle] baseline = false` opts this repo out of a "
    + "baseline, so none was written; fix the findings instead"
)


class _PathReport(NamedTuple):
    """What reporting one path produced."""

    has_failure: bool
    fired: set[str]
    tolerated: int
    """Findings that printed as warnings, which the run summary reports."""


class _Reporting(NamedTuple):
    """Everything reporting a path needs beyond the path and its findings."""

    promoted: frozenset[str]
    """Rule ids that print and fail as errors whatever their default."""
    diff_scope: DiffScope | None
    """The diff `--diff` compares against, or `None` outside a diff run."""
    grandfathered: Baseline | None
    """The loaded baseline, or `None` when the repo has none."""
    root: Path
    """The directory the baseline's keys are relative to."""


class _Scope(NamedTuple):
    """The files a run covers and the rules it runs over them."""

    roots: list[Path]
    """The path arguments as given, for config discovery and package scans."""
    paths: Sequence[Path]
    """The path arguments with each directory expanded to its files."""
    enabled: frozenset[str]
    promoted: frozenset[str]


def _run_lint(argv: list[str]) -> int:
    """Resolves the rule set, optionally fixes, and reports each path.

    A directory argument is expanded to the lintable files beneath it before
    reporting, so a directory recurses instead of silently linting nothing.
    Config discovery and the whole-package scan root are resolved from the
    original arguments rather than the expanded file list, so a directory
    argument still finds the `pyproject.toml` and package root it pointed at
    instead of one belonging to an arbitrary file inside it.
    """
    options = parse_args(argv)
    scope = _resolve_scope(options)
    if scope is None:
        return 2
    writing = options.write_baseline or options.update_baseline
    if writing and baseline_opted_out(scope.roots):
        print(_OPTED_OUT, file=sys.stderr)
        return 2
    package = lint_package(scope.paths, scope.enabled, root_paths=scope.roots)
    if writing:
        return _write_baseline(options, scope, package)
    reporting = _resolve_reporting(options, scope)
    if reporting is None:
        return 2
    failed = False
    fixed: list[Path] = []
    fired: set[str] = set()
    tolerated = 0
    for path in scope.paths:
        if options.fix and fix_path(path, scope.enabled):
            fixed.append(path)
        extra = package.get(path.resolve(), [])
        report = _report_path(path, scope.enabled, reporting, extra)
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
    enabled: frozenset[str],
    reporting: _Reporting,
    extra: Sequence[Violation],
) -> _PathReport:
    """Prints a path's findings and reports what they came to.

    `extra` carries whole-package findings already scoped to this path, merged
    with the per-file findings before the diff and baseline filters run. A rule
    in `reporting.promoted` prints and fails as an error whatever its default
    severity.
    """
    violations = sorted(set(lint_path(path, enabled)) | set(extra))
    if reporting.diff_scope is not None and violations:
        touched = reporting.diff_scope.changed_lines(path)
        if touched is not None:
            violations = [v for v in violations if v.line in touched]
    if (base := reporting.grandfathered) is not None:
        violations = list(
            baseline_file.filter_baselined(path, violations, base, reporting.root)
        )
    failed = False
    fired: set[str] = set()
    tolerated = 0
    for line, col, rule, message in violations:
        severity = Severity.ERROR if rule in reporting.promoted else severity_of(rule)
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
        promoted=scope.promoted,
        diff_scope=None if diff_base is None else DiffScope(diff_base),
        grandfathered=_load_baseline(options, scope.roots),
        root=repo_root(scope.roots),
    )


def _load_baseline(options: argparse.Namespace, roots: list[Path]) -> Baseline | None:
    """Reads the repo's baseline, or `None` when there is none to apply."""
    if options.no_baseline:
        return None
    path = resolve_baseline_path(roots)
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
    does not exist or the config names an unknown rule id, so neither is
    mistaken for a clean run. Writing a baseline with no path argument scans
    the working directory, since a baseline covers a tree rather than a file
    list.
    """
    missing = [path for path in options.paths if not path.exists()]
    if missing:
        listed = ", ".join(str(path) for path in missing)
        print(f"repostyle: no such path: {listed}", file=sys.stderr)
        return None
    writing = options.write_baseline or options.update_baseline
    roots = options.paths or ([Path.cwd()] if writing else [])
    try:
        enabled, promoted = resolve_rules_for_paths(roots)
    except ValueError as error:
        print(f"repostyle: {error}", file=sys.stderr)
        return None
    if options.warnings_as_errors is not None:
        promoted = (
            frozenset(ALL_RULE_IDS) if options.warnings_as_errors else frozenset[str]()
        )
    return _Scope(
        roots=roots, paths=expand_paths(roots), enabled=enabled, promoted=promoted
    )


def _write_baseline(
    options: argparse.Namespace,
    scope: _Scope,
    package: Mapping[Path, Sequence[Violation]],
) -> int:
    """Records the scanned tree's findings as grandfathered and reports where.

    Returns 2 when no `repostyle.toml` or `pyproject.toml` marks the repo root,
    since a baseline whose keys are relative to a guessed root would not match
    the keys a later run computes. Returns 2 as well when a scanned file does
    not parse, since its rule findings are unknown and recording none would
    erase its counts.
    """
    path = resolve_baseline_path(scope.roots) or _default_baseline_path(scope.roots)
    if path is None:
        print(
            "repostyle: no repostyle.toml or pyproject.toml found, so there is "
            + "nowhere to anchor a baseline; run from inside the repo",
            file=sys.stderr,
        )
        return 2
    root = repo_root(scope.roots)
    try:
        findings = baseline_findings(scope.paths, scope.enabled, package)
    except ValueError as error:
        print(f"repostyle: {error}", file=sys.stderr)
        return 2
    current = baseline_file.build(findings, root, frozenset(scope.enabled))
    existing = baseline_file.load(path) if path.is_file() else None
    written = (
        baseline_file.refresh(existing, current, baseline_file.keys(findings, root))
        if options.update_baseline and existing is not None
        else current
    )
    baseline_file.save(path, written)
    total = sum(
        count for per_rule in written.counts.values() for count in per_rule.values()
    )
    print(
        f"repostyle: wrote {path} grandfathering {total} finding(s) across "
        + f"{len(written.counts)} file(s)",
        file=sys.stderr,
    )
    return 0


def _default_baseline_path(roots: list[Path]) -> Path | None:
    """Returns where a first baseline goes: beside the pyproject file."""
    if not roots:
        return None
    pyproject = find_config_file(roots[0])
    return None if pyproject is None else pyproject.parent / DEFAULT_BASELINE_NAME


if __name__ == "__main__":
    sys.exit(main())
