"""Caches that last for one lint call, so repeated calls do not grow memory.

A lint call -- one file's per-file pass, one package scan, or one fix -- opens
a scan, and every function wrapped in `scan_cached` remembers its results until
the outermost scan closes. Each package rule reads every file's tree, so within
a scan a file is parsed and walked once however many rules read it; once the
scan closes, nothing it parsed stays in memory. Outside a scan a wrapped
function computes its result afresh on every call.
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Generator, Hashable
from contextlib import contextmanager


class _ScanState:
    """Counts open scans and holds the stores the last one to close empties."""

    def __init__(self) -> None:
        self.depth = 0
        self.clears: list[Callable[[], None]] = []

    def close(self) -> None:
        """Closes one scan, emptying every store when it was the outermost."""
        self.depth -= 1
        if not self.depth:
            for clear in self.clears:
                clear()


_STATE = _ScanState()


@contextmanager
def scan() -> Generator[None]:
    """Opens a scan for the duration of the `with` block or decorated call.

    Scans nest, and the stores empty only when the outermost one closes.
    """
    _STATE.depth += 1
    try:
        yield
    finally:
        _STATE.close()


def scan_cached[K: Hashable, V](function: Callable[[K], V]) -> Callable[[K], V]:
    """Wraps a one-argument function to remember its results within a scan.

    The argument is the cache key, so it must be hashable, and a result must
    stay valid for as long as the scan: the files on disk do not change during
    one.
    """
    return _ScanCached(function)


class _ScanCached[K: Hashable, V]:
    """A function whose results last until the outermost scan closes."""

    def __init__(self, function: Callable[[K], V]) -> None:
        self._function = function
        self._results: dict[K, V] = {}
        _STATE.clears.append(self._results.clear)
        _ = functools.update_wrapper(self, function)

    def __call__(self, key: K) -> V:
        """Returns the result for `key`, computing it once per scan."""
        if not _STATE.depth:
            return self._function(key)
        if key not in self._results:
            self._results[key] = self._function(key)
        return self._results[key]
