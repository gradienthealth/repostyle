"""Caches that last for one lint call, so repeated calls do not grow memory.

A lint call -- one file's per-file pass, one package scan, or one fix -- opens
a scan, and every function wrapped in `scan_cached` remembers its results in
that scan's store until the scan closes. Each package rule reads every file's
tree, so within a scan a file is parsed and walked once however many rules read
it; once the scan closes, nothing it parsed stays in memory. Outside a scan a
wrapped function computes its result afresh on every call.

The current scan is a context variable, so a call made inside another call's
scan shares its store, while a call on another thread keeps its own unless that
thread started with a copy of the caller's context.
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Generator, Hashable
from contextlib import contextmanager
from contextvars import ContextVar
from typing import cast

_CURRENT: ContextVar[_Store | None] = ContextVar("repostyle_scan", default=None)


@contextmanager
def scan() -> Generator[None]:
    """Opens a scan for the duration of the `with` block or decorated call.

    A scan opened inside another one joins it, so the store is dropped only
    when the outermost scan closes.
    """
    if _CURRENT.get() is not None:
        yield
        return
    token = _CURRENT.set(_Store())
    try:
        yield
    finally:
        _CURRENT.reset(token)


def scan_cached[K: Hashable, V](function: Callable[[K], V]) -> Callable[[K], V]:
    """Wraps a one-argument function to remember its results within a scan.

    The argument is the cache key, so it must be hashable, and a result must
    stay valid for as long as the scan: the files on disk do not change during
    one.
    """
    return _ScanCached(function)


class _ScanCached[K: Hashable, V]:
    """A function whose results last as long as the scan that computed them."""

    def __init__(self, function: Callable[[K], V]) -> None:
        self._function = function
        _ = functools.update_wrapper(self, function)

    def __call__(self, key: K) -> V:
        """Returns the result for `key`, computing it once per scan."""
        store = _CURRENT.get()
        if store is None:
            return self._function(key)
        results = store.results.setdefault(id(self), {})
        if key not in results:
            results[key] = self._function(key)
        return cast("V", results[key])


class _Store:
    """The results one scan's cached functions have computed so far."""

    def __init__(self) -> None:
        self.results: dict[int, dict[Hashable, object]] = {}
        """Per cached function, keyed by its identity, its results by key."""
