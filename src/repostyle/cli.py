"""Console-script entry point invoked by the pre-commit hook.

Parses the lint and `explain` commands and runs them.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Sequence
from contextlib import ExitStack
from pathlib import Path
from typing import NamedTuple

from repostyle._parallel import ScopeFindings, lint_scope
from repostyle._reporting import prepare_reporting, report_scope
from repostyle.explain import explain_rule
from repostyle.project_baselines import (
    BaselinePlan,
    check_baselines,
    projects_by_anchor,
    write_baselines,
)
from repostyle.projects import Project, lint_projects, resolve_projects
from repostyle.rules import ALL_RULE_IDS
from repostyle.runner import baseline_opted_out, expand_paths


def console_main() -> int:
    """Runs the `repostyle` command, linting in up to one worker per CPU.

    The console script and `python -m repostyle.cli` start here.
    """
    return main(default_jobs=os.cpu_count() or 1)


def main(argv: list[str] | None = None, *, default_jobs: int = 1) -> int:
    """Lints the given paths, or explains a rule, and returns the exit code.

    Dispatches to the `explain` subcommand when it leads the arguments;
    otherwise lints. Linting returns 2 when a path does not exist, the rule set
    cannot be resolved, or a baseline write is refused; 1 when an
    error-severity finding remains or a file was fixed; and 0 otherwise.
    `explain` returns 2 for an unknown id and 0 otherwise.

    Args:
        default_jobs: The worker count when the arguments pass no `--jobs`. It
            is 1 by default, since a spawned worker re-runs the calling script,
            which may call `main` again outside a `__main__` guard.
    """
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] == "explain":
        return _run_explain(args[1:])
    return _run_lint(args, default_jobs)


def _run_explain(argv: list[str]) -> int:
    """Prints the explanation card for each named rule, or every rule.

    Returns 2 when any named id is unknown, after printing the cards for the
    ids that resolve.
    """
    parser, options = _parse_explain_args(argv)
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


_OPTED_OUT = (
    "repostyle: `[tool.repostyle] baseline = false` opts a project this run "
    + "covers out of a baseline, so none was written; fix the findings instead"
)


class _Scope(NamedTuple):
    """The files a run covers and the rules it runs over them."""

    roots: list[Path]
    """The path arguments as given; the first locates the diff base."""
    paths: Sequence[Path]
    """The path arguments with each directory expanded to its files."""
    projects: tuple[Project, ...]
    """The expanded files grouped by config root, each with its own rules."""


def _run_lint(argv: list[str], default_jobs: int) -> int:
    """Resolves the rule set, optionally fixes, and reports each path.

    A directory argument is expanded to the lintable files beneath it before
    reporting, so a directory recurses instead of silently linting nothing.
    Each file is linted, promoted, and package-scanned with its own project's
    settings and baseline, and reported in expansion order. The diff base comes
    from the first argument's repository.
    """
    options = _parse_args(argv, default_jobs=default_jobs)
    scope = _resolve_scope(options)
    if scope is None:
        return 2
    if options.write_baseline or options.update_baseline:
        try:
            plan = check_baselines(
                scope.projects, scope.roots, should_refresh=options.update_baseline
            )
        except ValueError as error:
            return _refuse(scope, [f"repostyle: {error}"])
        return _lint_scope(options, scope, lambda found: _write_baselines(plan, found))
    prepared = prepare_reporting(options, scope.projects, scope.roots)
    reporting = prepared.reporting
    if reporting is None:
        return _refuse(scope, prepared.notices)

    def report(found: ScopeFindings) -> int:
        for notice in prepared.notices:
            print(notice, file=sys.stderr)
        return report_scope(options, reporting, scope.projects, scope.paths, found)

    return _lint_scope(options, scope, report)


def _lint_scope(
    options: argparse.Namespace,
    scope: _Scope,
    finish: Callable[[ScopeFindings], int],
) -> int:
    """Lints the scope and returns what `finish` makes of the findings.

    Returns 2 after explaining on stderr when a package rule rejects its
    project's settings. A baseline write never fixes.
    """
    writing = options.write_baseline or options.update_baseline
    with ExitStack() as stack:
        try:
            found = stack.enter_context(
                lint_scope(
                    scope.projects,
                    scope.paths,
                    jobs=options.jobs,
                    should_fix=options.fix and not writing,
                )
            )
        except ValueError as error:
            print(f"repostyle: {error}", file=sys.stderr)
            return 2
        return finish(found)


def _parse_args(argv: list[str], *, default_jobs: int) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="repostyle")
    _ = parser.add_argument("paths", nargs="*", type=Path)
    _ = parser.add_argument(
        "--diff",
        action="store_true",
        help=(
            "deprecated: report only findings on lines changed versus "
            + "--diff-base; use --write-baseline instead"
        ),
    )
    _ = parser.add_argument(
        "--diff-base",
        default=None,
        metavar="REF",
        help=(
            "the ref --diff compares against (default: the merge-base with "
            + "the repo's default branch)"
        ),
    )
    _ = parser.add_argument(
        "--fix",
        action="store_true",
        help="fix the mechanically-fixable findings in place before reporting",
    )
    _ = parser.add_argument(
        "--jobs",
        type=_job_count,
        default=default_jobs,
        metavar="N",
        help=(
            "lint files in up to N worker processes; 1 lints in this process "
            + "(default: one per CPU for the repostyle command)"
        ),
    )
    _ = parser.add_argument(
        "--warnings-as-errors",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "fail on every finding, whatever its default severity (default: "
            + "off; config may promote individual rules)"
        ),
    )
    _ = parser.add_argument(
        "--write-baseline",
        action="store_true",
        help="record the tree's current findings as grandfathered and exit",
    )
    _ = parser.add_argument(
        "--update-baseline",
        action="store_true",
        help=(
            "refresh the baseline: drop findings since fixed, admit only the "
            + "backlog of rules the baseline predates, and exit"
        ),
    )
    _ = parser.add_argument(
        "--no-baseline",
        action="store_true",
        help="report every finding, ignoring the repo's baseline",
    )
    _ = parser.add_argument(
        "--no-explain-hint",
        action="store_true",
        help="suppress the per-rule 'run explain' pointer printed on findings",
    )
    return parser.parse_args(argv)


def _job_count(text: str) -> int:
    """Parses a `--jobs` value, which must be a whole number of at least 1.

    Raises:
        argparse.ArgumentTypeError: When `text` is not a positive integer.
    """
    try:
        count = int(text)
    except ValueError:
        count = 0
    if count < 1:
        message = f"expected a positive integer, got {text!r}"
        raise argparse.ArgumentTypeError(message)
    return count


def _parse_explain_args(
    argv: list[str],
) -> tuple[argparse.ArgumentParser, argparse.Namespace]:
    """Parses arguments for the `repostyle explain` subcommand.

    Returns:
        The configured argument parser and its parsed options namespace.
    """
    parser = argparse.ArgumentParser(prog="repostyle explain")
    _ = parser.add_argument("rules", nargs="*", metavar="RSnnn")
    _ = parser.add_argument(
        "--all", action="store_true", help="print every rule's card"
    )
    return parser, parser.parse_args(argv)


def _refuse(scope: _Scope, messages: Sequence[str]) -> int:
    """Prints why the run stops before any file is linted, and returns 2.

    The package scans run first, as they would before a full run's own checks,
    so a package rule that rejects its settings is the error reported.
    """
    try:
        _ = lint_projects(scope.projects)
    except ValueError as error:
        print(f"repostyle: {error}", file=sys.stderr)
        return 2
    for message in messages:
        print(message, file=sys.stderr)
    return 2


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
    except ValueError as error:
        print(f"repostyle: {error}", file=sys.stderr)
        return None
    if options.warnings_as_errors is not None:
        promoted = (
            frozenset(ALL_RULE_IDS) if options.warnings_as_errors else frozenset[str]()
        )
        projects = tuple(project._replace(promoted=promoted) for project in projects)
    return _Scope(roots=roots, paths=paths, projects=projects)


def _write_baselines(plan: BaselinePlan, found: ScopeFindings) -> int:
    """Writes each checked baseline from the run's findings.

    Returns 2 after explaining on stderr when a baseline cannot be written, and
    0 after naming each file written.
    """
    try:
        reports = write_baselines(
            plan, found.package, lambda path: found.file_result(path).violations
        )
    except ValueError as error:
        print(f"repostyle: {error}", file=sys.stderr)
        return 2
    for line in reports:
        print(f"repostyle: {line}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(console_main())
