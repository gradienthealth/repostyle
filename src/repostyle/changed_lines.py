"""Maps a file to the new-file line numbers a git diff added or modified.

This backs the CLI's deprecated `--diff` mode: a finding is reported only when
its own line is one the change touched. The intersection is on the finding's
own line -- a whole-unit finding reported at a `def` re-arms only when that
line changes, not on an edit elsewhere in its body.
"""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple

_HUNK_HEADER = re.compile(rb"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)
_NEW_FILE = re.compile(rb"^new file mode ", re.MULTILINE)

# Refs tried, in order, when no `--diff-base` is given. The remote's recorded
# default branch comes first; the rest cover a repo whose `origin/HEAD` was
# never set, and a clone with no remote at all.
_BASE_CANDIDATES = ("origin/main", "origin/master", "main", "master")


def resolve_diff_base(start: Path, requested: str | None) -> str | None:
    """Returns the commit `--diff` compares against, or `None` if unresolved.

    The default is the merge-base of `HEAD` and the repo's default branch,
    which is the commit a pull request branched from -- the same scope whether
    the run is a local commit hook or a CI pass over a checked-out branch.
    Comparing against `HEAD` instead would report nothing at all in CI, where
    the tree is clean.

    Args:
        start: A path inside the repo to resolve the base against.
        requested: An explicit ref, verified rather than trusted so an unknown
            one refuses the run instead of silently widening its scope.

    Returns:
        `requested` unchanged when it names a commit, the resolved merge-base
        commit when it does not, or `None` when the ref is unknown, no default
        branch is reachable (a shallow clone that never fetched one), or the
        path is not in a git work tree.
    """
    directory = start if start.is_dir() else start.parent
    if requested is not None:
        return requested if _rev_parse(requested, directory) else None
    for ref in _base_candidates(directory):
        merge_base = _run_git(["merge-base", "HEAD", ref], directory)
        if merge_base.returncode == 0:
            return os.fsdecode(merge_base.stdout).strip()
    return None


def _base_candidates(directory: Path) -> tuple[str, ...]:
    """Returns the refs to try as a default branch, best candidate first."""
    recorded = _run_git(
        ["symbolic-ref", "--short", "refs/remotes/origin/HEAD"], directory
    )
    if recorded.returncode != 0:
        return _BASE_CANDIDATES
    return (os.fsdecode(recorded.stdout).strip(), *_BASE_CANDIDATES)


def _rev_parse(ref: str, directory: Path) -> bool:
    """Reports whether `ref` names a commit in the repo holding `directory`."""
    probe = _run_git(["rev-parse", "--verify", f"{ref}^{{commit}}"], directory)
    return probe.returncode == 0


class _Moves(NamedTuple):
    """The files a diff against one base renamed or copied, by repo path."""

    renames: Mapping[str, str]
    """Each renamed file's destination mapped to its source."""
    copies: frozenset[str]
    """The destinations of exact copies of files in the base."""


class DiffScope:
    """Maps files to the new-file lines a diff against one base touches.

    Finding renames and copies diffs the whole tree, so a scope does it once
    per repository and reuses the result for every file in it.
    """

    def __init__(self, base: str) -> None:
        """Starts a scope for diffs against the commit `base`."""
        self._base = base
        self._moves: dict[str, _Moves | None] = {}

    def changed_lines(self, path: Path) -> frozenset[int] | None:
        """Returns the new-file line numbers `path` adds or modifies.

        A file added since the base includes line 1, even when it is empty, so
        a finding anchored to the top of a new file is kept. A renamed file
        counts only the lines its rename edited, and an exact copy of a file in
        the base counts none. An empty file is never a copy, since git pairs
        any two empty files; it counts line 1 unless it is a rename.

        Returns:
            `None` when the change set cannot be trusted -- git is unavailable,
            the base is unknown, or `path` is untracked -- so the caller
            reports every finding rather than hide one, or an empty set for a
            tracked file with no diff against the base.
        """
        diff = _run_git(
            [
                "--literal-pathspecs",
                "diff",
                "--no-color",
                "--no-ext-diff",
                "--unified=0",
                "--inter-hunk-context=0",
                "--text",
                self._base,
                "--",
                path.name,
            ],
            path.parent,
        )
        if diff.returncode != 0:
            return None
        lines = _new_lines(diff.stdout)
        if _NEW_FILE.search(diff.stdout) is not None:
            moved = self._moved_lines(path)
            lines = lines | {1} if moved is None else moved
        if not lines and not _is_tracked(path):
            # An untracked file has no diff at all, so an empty result is the
            # only case mistakable for an unchanged tracked file.
            return None
        return lines

    def _moved_lines(self, path: Path) -> frozenset[int] | None:
        """Returns an added file's lines changed against its move source.

        The result is `None` when the file has no rename or copy source in the
        base.
        """
        location = _run_git(
            ["rev-parse", "--show-toplevel", "--show-prefix"], path.parent
        )
        if location.returncode != 0:
            return None
        top, prefix = os.fsdecode(location.stdout).split("\n")[:2]
        root = Path(top)
        destination = prefix + path.name
        if top not in self._moves:
            self._moves[top] = _find_moves(root, self._base)
        moves = self._moves[top]
        if moves is None:
            return None
        source = moves.renames.get(destination)
        if source is not None:
            return _rename_lines(root, self._base, source, destination)
        if destination in moves.copies and path.stat().st_size > 0:
            return frozenset()
        return None


def _find_moves(root: Path, base: str) -> _Moves | None:
    """Returns the renames and exact copies in the diff of `root` from `base`.

    Git uses one similarity threshold for renames and copies, so a rename pairs
    at git's default while a copy must match exactly: a new file that merely
    resembles an existing one is new code. The exact pass keeps renames too,
    since git may label one of two identical additions a rename and the other a
    copy. The result is `None` when git fails, so every added file counts as
    new.
    """
    renames = _move_records(root, base, ["-M", "--diff-filter=R"])
    copies = _move_records(
        root, base, ["-C100%", "--find-copies-harder", "--diff-filter=RC"]
    )
    if renames is None or copies is None:
        return None
    return _Moves(
        renames={destination: source for source, destination in renames},
        copies=frozenset(destination for _, destination in copies),
    )


def _is_tracked(path: Path) -> bool:
    """Reports whether git tracks `path`."""
    listed = _run_git(
        ["--literal-pathspecs", "ls-files", "--error-unmatch", "--", path.name],
        path.parent,
    )
    return listed.returncode == 0


def _move_records(
    root: Path, base: str, detection: list[str]
) -> list[tuple[str, str]] | None:
    """Returns the (source, destination) pairs a status diff reports.

    The result is `None` when git fails.
    """
    status = _run_git(
        [
            "diff",
            "--no-color",
            "--no-ext-diff",
            "--no-relative",
            "--name-status",
            "-z",
            *detection,
            base,
            "--",
        ],
        root,
    )
    if status.returncode != 0:
        return None
    # Each record is a status, its source, and its destination
    fields = [os.fsdecode(field) for field in status.stdout.split(b"\0")]
    return [(fields[i + 1], fields[i + 2]) for i in range(0, len(fields) - 2, 3)]


def _rename_lines(
    root: Path, base: str, source: str, destination: str
) -> frozenset[int] | None:
    """Returns the lines a rename edited, or `None` if git does not pair it."""
    diff = _run_git(
        [
            "--literal-pathspecs",
            "diff",
            "--no-color",
            "--no-ext-diff",
            "--no-relative",
            "--unified=0",
            "--inter-hunk-context=0",
            "--text",
            "-M",
            "--diff-filter=R",
            base,
            "--",
            source,
            destination,
        ],
        root,
    )
    if diff.returncode != 0 or b"\nrename to " not in diff.stdout:
        return None
    return _new_lines(diff.stdout)


def _new_lines(diff: bytes) -> frozenset[int]:
    """Returns the new-file line numbers a `--unified=0` diff's hunks cover."""
    lines: set[int] = set()
    for hunk in _HUNK_HEADER.finditer(diff):
        start = int(hunk.group(1))
        count = 1 if hunk.group(2) is None else int(hunk.group(2))
        lines.update(range(start, start + count))
    return frozenset(lines)


def _run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        check=False,
    )
