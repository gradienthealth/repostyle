"""Repo-style lint rules not covered by off-the-shelf tools.

The package re-exports its public rule API from focused internal export modules
so callers can import any rule symbol from `repostyle.rules`.
"""

from typing import TYPE_CHECKING

from repostyle.rules import _exports_checks, _exports_core, _exports_ids
from repostyle.rules._exports_checks import *
from repostyle.rules._exports_core import *
from repostyle.rules._exports_ids import *

if TYPE_CHECKING:
    __all__: list[str]
else:
    __all__ = sorted(
        name
        for module in (
            _exports_core,
            _exports_ids,
            _exports_checks,
        )
        for name in vars(module)
        if not name.startswith("_")
    )
