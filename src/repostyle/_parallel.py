"""Runs a lint's package scans and per-file pass, in worker processes."""

from __future__ import annotations

import multiprocessing
import pickle
import sys
import warnings
from collections.abc import Generator, Iterator, Mapping, Sequence
from concurrent.futures import Future, ProcessPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple, cast

from repostyle.projects import Project, lint_projects
from repostyle.rules import Violation
from repostyle.runner import fix_path, lint_path

# Spawning the workers takes about 0.15 s, which a batch this size repays
_MIN_PARALLEL_FILES = 16

# The most workers ProcessPoolExecutor accepts on Windows
_WINDOWS_MAX_WORKERS = 61


class FileResult(NamedTuple):
    """What the per-file pass produced for one path."""

    is_fixed: bool
    """Whether `--fix` rewrote the file before it was linted."""
    violations: Sequence[Violation]
    """The file's per-file findings, after suppressions."""


class ScopeFindings(NamedTuple):
    """The package findings and per-file results of one run."""

    package: Mapping[Path, Sequence[Violation]]
    """Whole-package findings keyed by each path's resolved location."""
    files: Iterator[FileResult]
    """Per-file results in the order of the linted paths."""


@contextmanager
def lint_scope(
    projects: Sequence[Project],
    paths: Sequence[Path],
    *,
    jobs: int,
    should_fix: bool,
) -> Generator[ScopeFindings]:
    """Runs each project's package scan and the per-file pass over `paths`.

    Each path is linted with the rules of the project in `projects` that holds
    it. With `jobs` above 1 and at least `_MIN_PARALLEL_FILES` paths, up to
    `jobs` worker processes lint the paths, largest first, while this process
    runs the package scans; otherwise each path is linted in this process as
    its result is read. Closing the block stops any workers still running.

    Under `should_fix` the scans finish first, and then this process fixes and
    lints each path in turn, whatever `jobs` says. A rule can read another
    file, such as a test's `conftest.py`, so each path is linted only after the
    paths before it are fixed, and a failure stops the run before any later
    file is rewritten.

    Raises:
        ValueError: When a package rule rejects its project's settings.
    """
    enabled = {path: project.enabled for project in projects for path in project.paths}
    executor = None if should_fix else _start_workers(len(paths), jobs)
    if executor is None:
        package = lint_projects(projects)
        files = (
            _lint_one(path, enabled[path], should_fix=should_fix) for path in paths
        )
        yield ScopeFindings(package, files)
        return
    try:
        largest_first = sorted(
            range(len(paths)), key=lambda index: _file_size(paths[index]), reverse=True
        )
        queued = {
            index: executor.submit(
                _lint_one, paths[index], enabled[paths[index]], should_fix=False
            )
            for index in largest_first
        }
        package = lint_projects(projects)
        yield ScopeFindings(package, _results(queued[i] for i in range(len(paths))))
    finally:
        executor.shutdown(cancel_futures=True)


def _file_size(path: Path) -> int:
    """Returns the size of the file at `path`, or 0 when it cannot be read."""
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _lint_one(path: Path, enabled: frozenset[str], *, should_fix: bool) -> FileResult:
    """Fixes, under `should_fix`, and lints one path."""
    is_fixed = should_fix and fix_path(path, enabled)
    return FileResult(is_fixed, lint_path(path, enabled))


def _results(futures: Iterator[Future[FileResult]]) -> Iterator[FileResult]:
    """Yields each future's result in turn."""
    for future in futures:
        yield future.result()


def _start_workers(count: int, jobs: int) -> ProcessPoolExecutor | None:
    """Starts workers for `count` paths, or returns `None` to lint here.

    The pass stays in this process when it is too small to repay the workers,
    when a spawned worker could not import the caller's `__main__` module, as
    for a script read from standard input, and when a worker could not apply
    the caller's warning filters. Under context-aware warnings the active
    filters live in the caller's context rather than in `warnings.filters`, and
    a filter's category must be importable by name in a new process.
    """
    workers = min(jobs, count)
    if sys.platform == "win32":
        workers = min(workers, _WINDOWS_MAX_WORKERS)
    filters = list(warnings.filters)
    if (
        workers <= 1
        or count < _MIN_PARALLEL_FILES
        or sys.flags.context_aware_warnings
        or not _main_is_importable()
        or not all(_is_importable(row[2]) for row in filters)
        or not _can_send(filters)
    ):
        return None
    return ProcessPoolExecutor(
        max_workers=workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=_start_worker,
        initargs=(filters,),
    )


def _can_send(filters: Sequence[object]) -> bool:
    """Reports whether `filters` pickle, as a worker's start arguments must.

    A category can pass `_is_importable` and still fail here, as when its
    module was reloaded and its name now resolves to a different class.
    """
    try:
        _ = pickle.dumps(filters)
    except pickle.PicklingError:
        return False
    return True


def _is_importable(category: type | tuple[type, ...]) -> bool:
    """Reports whether a new process can import each class in `category`.

    A class in `__main__` may sit behind the caller's `__main__` guard, which a
    spawned worker does not run, and a class defined in a function or in a
    module with no import spec has no name to import it by.
    """
    for cls in category if isinstance(category, tuple) else (category,):
        module = sys.modules.get(cls.__module__)
        if (
            cls.__module__ == "__main__"
            or "<locals>" in cls.__qualname__
            or getattr(module, "__spec__", None) is None
        ):
            return False
    return True


def _main_is_importable() -> bool:
    """Reports whether a spawned worker can import the `__main__` module.

    A spawned worker imports `__main__` before its first task, by module name
    when the program ran with `-m` and otherwise from its file. A program with
    neither a name nor a file, like an interactive session, needs no import.
    """
    main = sys.modules.get("__main__")
    if main is None or getattr(main, "__spec__", None) is not None:
        return True
    main_path = getattr(main, "__file__", None)
    return main_path is None or Path(main_path).is_file()


def _start_worker(filters: Sequence[object]) -> None:
    """Installs the caller's warning filters in a new worker.

    A file that parses with a `SyntaxWarning` must lint the same in a worker as
    in the caller, including when the caller turned the warning into an error.
    The filters are copied as they are, since a filter's message and module can
    be plain strings that `warnings.filterwarnings` would compile as patterns.
    """
    warnings.resetwarnings()
    cast("list[object]", warnings.filters)[:] = filters
