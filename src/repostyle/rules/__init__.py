"""Repo-style lint rules not covered by off-the-shelf tools.

The package re-exports its public rule API from focused internal export modules
so callers can import any rule symbol from `repostyle.rules`.
"""

from typing import TYPE_CHECKING

from repostyle.rules import (
    _exports_code_checks,
    _exports_core,
    _exports_fixes,
    _exports_ids_a_to_m,
    _exports_ids_n_to_z,
    _exports_prose_checks,
)
from repostyle.rules._exports_code_checks import *
from repostyle.rules._exports_core import *
from repostyle.rules._exports_fixes import *
from repostyle.rules._exports_ids_a_to_m import *
from repostyle.rules._exports_ids_n_to_z import *
from repostyle.rules._exports_prose_checks import *

if TYPE_CHECKING:
    __all__: list[str]
else:
    __all__ = sorted(
        name
        for module in (
            _exports_core,
            _exports_ids_a_to_m,
            _exports_ids_n_to_z,
            _exports_prose_checks,
            _exports_code_checks,
            _exports_fixes,
        )
        for name in vars(module)
        if not name.startswith("_")
    )
