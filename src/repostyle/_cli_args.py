"""Command-line parsing for the lint and `explain` commands."""

from __future__ import annotations

import argparse
from pathlib import Path


def parse_args(argv: list[str], *, default_jobs: int) -> argparse.Namespace:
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


def parse_explain_args(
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
