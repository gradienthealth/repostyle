"""Repo-style lint rules not covered by off-the-shelf tools.

The package re-exports its public rule API from focused internal export modules
so callers can import any rule symbol from `repostyle.rules`.
"""

from repostyle.rules import (
    _exports_code_checks,
    _exports_fixes,
    _exports_ids,
    _exports_prose_checks,
)

_EXPORT_MODULES = (
    _exports_ids,
    _exports_prose_checks,
    _exports_code_checks,
    _exports_fixes,
)

__all__: list[str] = []
__all__ += _exports_ids.__all__
__all__ += _exports_prose_checks.__all__
__all__ += _exports_code_checks.__all__
__all__ += _exports_fixes.__all__


def __getattr__(name: str) -> object:
    """Resolves a public rule symbol from its owning export module."""
    for module in _EXPORT_MODULES:
        if name in module.__all__:
            value: object = getattr(module, name)
            globals()[name] = value
            return value
    message = f"module {__name__!r} has no attribute {name!r}"
    raise AttributeError(message)


def __dir__() -> list[str]:
    """Lists the package's public API alongside its loaded globals."""
    return sorted(set(globals()) | set(__all__))
