"""Discovers lintable files while pruning non-project trees."""

from __future__ import annotations

import os
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from repostyle._gitignore import (
    GitignoreRules,
    gitignore_prunes_dir,
    parse_gitignore,
)
from repostyle._shared import (
    bool_config,
    dir_matches_config_glob,
    find_config_file,
    find_project_config,
    is_object_list,
    is_project_root,
    matches_config_glob,
    repostyle_table,
)
from repostyle.languages import DEFAULT_LANGUAGES, language_for
from repostyle.languages import LINTABLE_SUFFIXES as LINTABLE_SUFFIXES

# Directories never holding first-party source, pruned during traversal when
# building the whole-package index a package rule scans and when expanding a
# directory argument into its lintable files. The dot-prefixed names are
# version-control metadata and the caches and virtualenvs a working tree
# accumulates. Every other dot-directory is walked, because a repo keeps linted
# files in one: pre-commit hands this linter the workflow YAML under `.github`
# and the markdown under `.claude`, and a walk that skipped them would put a
# finding the gate reports beyond the reach of `--update-baseline`, which can
# only grandfather what it walks. A checkout nested under one of those -- an
# agent worktree under `.claude/` -- is pruned by `_is_nested_checkout`, which
# tests for a `.git` entry rather than matching a name.
_SKIPPED_DIRS = frozenset(
    {
        "build",
        "dist",
        "__pycache__",
        "node_modules",
        "venv",
        ".git",
        ".hg",
        ".svn",
        ".venv",
        ".tox",
        ".nox",
        ".eggs",
        ".cache",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".pytype",
        ".hypothesis",
        ".direnv",
        ".terraform",
        ".gradle",
        ".next",
        ".idea",
        ".vscode",
    }
)


def expand_paths(paths: Iterable[Path]) -> Sequence[Path]:
    """Replaces each directory argument with the lintable files beneath it.

    A directory is walked for files matching `LINTABLE_SUFFIXES`, pruning the
    `_SKIPPED_DIRS` names, Maven build output, and nested checkouts, while a
    file argument passes through whatever its suffix. Either way, a file is
    dropped when a `[tool.repostyle] exclude` glob matches it or its language
    is one the repo has not enabled, and a resolved path reachable from more
    than one argument appears once, spelled by a non-symlink path with the same
    suffix when one was found.
    """
    expanded: list[Path] = []
    positions: dict[Path, int] = {}
    for candidate in _kept_candidates(paths):
        resolved = candidate.resolve()
        position = positions.get(resolved)
        if position is None:
            positions[resolved] = len(expanded)
            expanded.append(candidate)
        elif _is_real_spelling_of(candidate, expanded[position]):
            expanded[position] = candidate
    return expanded


def _is_real_spelling_of(candidate: Path, kept: Path) -> bool:
    """Reports whether `candidate` should replace the symlink `kept`.

    Rules pick a file's language by its suffix, so a symlink is replaced only
    by a non-symlink path with the same suffix.
    """
    return (
        kept.is_symlink()
        and not candidate.is_symlink()
        and candidate.suffix == kept.suffix
    )


def _kept_candidates(paths: Iterable[Path]) -> Iterator[Path]:
    """Yields each argument's files that `exclude` and `languages` keep."""
    for path in paths:
        candidates = sorted(_lintable_files(path)) if path.is_dir() else [path]
        for candidate in candidates:
            if not _is_excluded(candidate) and not _is_unenabled(candidate):
                yield candidate


def _is_excluded(path: Path) -> bool:
    """Reports whether `path` is excluded from scanning by its config table.

    Matches `path` against the `[tool.repostyle] exclude` globs of its nearest
    `pyproject.toml`. An `exclude` match drops the file from every rule, not
    just the RS033 filename rule that `filename-ignore` governs.
    """
    pyproject = find_config_file(path)
    return matches_config_glob(path, pyproject, repostyle_table(pyproject), "exclude")


def _is_unenabled(path: Path) -> bool:
    """Reports whether `path` is in a language its repo has not enabled.

    A repo enables `DEFAULT_LANGUAGES` unless its `[tool.repostyle]
    languages` list names the set outright. A value that is not a list leaves
    the defaults, so a malformed nested config never silently drops Python. A
    path no language claims is not unenabled, so an explicit file of another
    type still passes through.
    """
    language = language_for(path)
    if language is None:
        return False
    table = repostyle_table(find_config_file(path))
    configured = table.get("languages")
    if not is_object_list(configured):
        return language.name not in DEFAULT_LANGUAGES
    return language.name not in configured


def _lintable_files(root: Path) -> Iterator[Path]:
    return _walk_matching(
        root, LINTABLE_SUFFIXES, should_apply_excludes=True, should_skip_projects=False
    )


def package_files(root: Path) -> tuple[tuple[Path, str], ...]:
    """Reads every first-party Python file under `root`.

    Passes `should_apply_excludes=False`, so a file an `exclude` glob silences
    is still read into the whole-package index. That asymmetry is deliberate: a
    public name used only by excluded generated code (a `_grpc`/`_pb2` stub)
    must still count as a cross-module reference, or RS029 would flag it
    should-be-private on the strength of the exclude alone. The structural
    `_SKIPPED_DIRS` and nested-checkout prunes and, under `respect-gitignore`,
    the `.gitignore` prune still apply, so a working-tree `venv`, a second
    checkout of the repo, or a gitignored tree is not read: each is outside
    this package, unlike an excluded file. A subdirectory whose config file
    holds repostyle settings is another project, so its tree is not read
    either; a monorepo member whose `pyproject.toml` has no `[tool.repostyle]`
    table is read as part of this one. A file symlink is read only when its
    target belongs to the same project and is not already read through another
    path, so a link into a sibling project adds none of its references.
    """
    root = root.resolve()
    base = root if root.is_dir() else root.parent
    project = find_project_config(base)
    walked = _walk_matching(
        base, frozenset({".py"}), should_apply_excludes=False, should_skip_projects=True
    )
    seen: set[Path] = set()
    files: list[tuple[Path, str]] = []
    for path in sorted(walked, key=lambda path: (path.is_symlink(), path)):
        resolved = path.resolve()
        if resolved in seen or (
            path.is_symlink() and find_project_config(resolved) != project
        ):
            continue
        seen.add(resolved)
        try:
            files.append((path, path.read_text(encoding="utf-8-sig")))
        except (OSError, UnicodeDecodeError):
            continue
    return tuple(sorted(files))


def _walk_matching(
    root: Path,
    suffixes: frozenset[str],
    *,
    should_apply_excludes: bool,
    should_skip_projects: bool,
) -> Iterator[Path]:
    """Yields the files under `root` matching `suffixes`, pruning as it walks.

    Descends with `os.walk`, dropping a pruned directory subtree before its
    files are enumerated: a `_SKIPPED_DIRS` name (a `venv`, `node_modules`, a
    build output, or a dot-prefixed cache) is never entered, so its files are
    never stat-ed or read. A directory holding its own `.git` is pruned the
    same way, so a nested checkout is not walked as part of this repo. Pruning
    during the walk keeps a run over a venv-heavy working tree from going
    CPU-bound. A dot-prefixed file matching `suffixes` is walked like any
    other, so a repo's `.pre-commit-config.yaml` is linted where it sits.

    When the config sets `respect-gitignore`, a directory the repo's root
    `.gitignore` names is pruned too, on both walks -- a gitignored tree is
    treated as not part of the repo at all, so it is invisible even to the
    whole-package index. That is the opposite of `exclude`, which keeps a file
    in the tree and only silences its findings.

    With `should_apply_excludes`, the config's `exclude` globs also prune a
    matching directory, so a wholly-excluded tree is never descended. A file is
    not exclude-filtered here; `expand_paths` drops an excluded file when it
    expands a directory argument. The whole-package index passes `False`, so an
    excluded file stays readable by the cross-module rules that must still
    count it.

    A directory whose config file holds repostyle settings roots a separate
    project: with `should_skip_projects` it is pruned, and otherwise its own
    `exclude` globs and `.gitignore` prune its subtree in place of the outer
    project's.

    Only children below `root` are pruned, never `root` itself, so a run from
    inside a worktree or under a pruned directory walks that tree rather than
    skipping it whole.
    """
    contexts = {
        Path(root): _walk_context(
            find_config_file(root), should_apply_excludes=should_apply_excludes
        )
    }
    for dirpath, dirnames, filenames in os.walk(root):
        parent = Path(dirpath)
        context = contexts.pop(parent)
        for name in dirnames:
            child_context = _child_context(
                parent / name,
                context,
                should_apply_excludes=should_apply_excludes,
                should_skip_projects=should_skip_projects,
            )
            if child_context is not None:
                contexts[parent / name] = child_context
        dirnames[:] = [name for name in dirnames if parent / name in contexts]
        for name in filenames:
            path = parent / name
            if path.suffix in suffixes and path.is_file():
                yield path


class _WalkContext(NamedTuple):
    """The config a walk prunes a project's directories by."""

    pyproject: Path | None
    table: Mapping[str, object]
    """The `exclude` globs' table, empty for a walk that applies none."""
    gitignore: GitignoreRules


def _child_context(
    child: Path,
    context: _WalkContext,
    *,
    should_apply_excludes: bool,
    should_skip_projects: bool,
) -> _WalkContext | None:
    """Returns the context to walk `child` under, or `None` to prune it.

    A `_SKIPPED_DIRS` name, a Maven `target/` output, or a nested repository
    checkout is always pruned, before its config is read. A child that roots a
    project of its own is pruned under `should_skip_projects` and otherwise
    entered under its own config, whose patterns then apply only below it.
    """
    if (
        child.name in _SKIPPED_DIRS
        or _is_nested_checkout(child)
        or _is_maven_output(child)
    ):
        return None
    if is_project_root(child):
        if should_skip_projects:
            return None
        return _walk_context(
            find_config_file(child), should_apply_excludes=should_apply_excludes
        )
    return None if _is_ignored_dir(child, *context) else context


def _is_ignored_dir(
    directory: Path,
    pyproject: Path | None,
    table: Mapping[str, object],
    gitignore: GitignoreRules,
) -> bool:
    """Reports whether a project's config prunes a directory's subtree.

    The directory is pruned when the config's `exclude` globs match its whole
    subtree, or when the repo's `.gitignore` names it and `respect-gitignore`
    is set. An empty `table` (the whole-package walk, which does not apply
    excludes) matches no `exclude` glob, but the `.gitignore` prune still
    applies there -- a gitignored tree is not part of the repo for any rule,
    including the cross-module index.
    """
    if dir_matches_config_glob(directory, pyproject, table, "exclude"):
        return True
    return gitignore_prunes_dir(directory, pyproject, gitignore)


def _is_maven_output(directory: Path) -> bool:
    """Reports whether a directory is Maven's `target/` build output.

    Maven writes generated sources and compiled classes beside the `pom.xml`
    that builds them. A `target` directory without one is ordinary source, so a
    Python package that happens to be named `target` is still walked.
    """
    return directory.name == "target" and (directory.parent / "pom.xml").is_file()


def _is_nested_checkout(directory: Path) -> bool:
    """Reports whether a directory holds a separate repository's working tree.

    A `.git` entry marks the root of a checkout -- a directory in a clone, a
    file in a linked worktree. That tree is another project rather than part of
    this one, so the walk stops at its root. Indexing a second copy of this
    repo would also silence RS029, since the copy of a module counts as a
    second module referencing every name the original defines.
    """
    return (directory / ".git").exists()


def _walk_context(
    pyproject: Path | None, *, should_apply_excludes: bool
) -> _WalkContext:
    """Returns the pruning context of the project `pyproject` configures."""
    table = repostyle_table(pyproject)
    gitignore = (
        parse_gitignore(pyproject.parent / ".gitignore")
        if pyproject is not None and bool_config(table, "respect-gitignore")
        else parse_gitignore(None)
    )
    return _WalkContext(pyproject, table if should_apply_excludes else {}, gitignore)
