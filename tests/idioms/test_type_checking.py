from pathlib import Path

import pytest

from repostyle.rules import (
    RS_STDLIB_TYPE_CHECKING_IMPORT,
    check_stdlib_type_checking_import,
)

_PY314 = '[project]\nname = "pkg"\nrequires-python = ">=3.14"\n'
_STDLIB_BLOCK = (
    "from typing import TYPE_CHECKING\n\n"
    + "if TYPE_CHECKING:\n    from collections.abc import Iterator\n"
)


class TestCheckStdlibTypeCheckingImport:
    @pytest.mark.parametrize(
        "source",
        [
            _STDLIB_BLOCK,
            "import typing\n\nif typing.TYPE_CHECKING:\n    import datetime\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    import collections.abc\n    from pathlib import Path\n",
        ],
        ids=["from_import", "qualified_guard", "several_imports"],
    )
    def test_StdlibOnlyBlock_FlagsTheIfLine(self, tmp_path: Path, source: str) -> None:
        target = _module(tmp_path, source)
        violations = list(check_stdlib_type_checking_import(target, source))
        assert [(v.rule, v.line) for v in violations] == [
            (RS_STDLIB_TYPE_CHECKING_IMPORT, 3)
        ]

    @pytest.mark.parametrize(
        "source",
        [
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    from collections.abc import Iterator\n    from pkg.models import Row\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    from .models import Row\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    import datetime\nelse:\n    os = None\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    from __future__ import annotations\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    import datetime\n    X = 1\n",
            "from typing import TYPE_CHECKING\n\n\ndef f() -> None:\n"
            + "    if TYPE_CHECKING:\n        import datetime\n",
            "from typing import TYPE_CHECKING\n\nif settings().TYPE_CHECKING:\n"
            + "    import datetime\n",
            "from typing import TYPE_CHECKING\n\nTYPE_CHECKING = True\n\n"
            + "if TYPE_CHECKING:\n    import datetime\n",
            "if TYPE_CHECKING:\n    import datetime\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    from subprocess import STARTUPINFO\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    import this\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    from pathlib import Path as open\n",
            "from typing import TYPE_CHECKING\nfrom re import *\n\n"
            + "if TYPE_CHECKING:\n    import datetime\n",
            'from typing import TYPE_CHECKING\n\nPath = "configured"\n\n'
            + "if TYPE_CHECKING:\n    from pathlib import Path\n",
            "from .typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    import datetime\n",
            "from typing import TYPE_CHECKING\n\nif FLAG:\n    TYPE_CHECKING = True\n\n"
            + "if TYPE_CHECKING:\n    import datetime\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    import datetime\n\ndel TYPE_CHECKING\n",
            'from typing import TYPE_CHECKING\n\nmatch "x":\n    case Path:\n'
            + "        pass\n\nif TYPE_CHECKING:\n    from pathlib import Path\n",
        ],
        ids=[
            "mixed_with_first_party",
            "relative_import",
            "else_branch",
            "future_import",
            "non_import_statement",
            "function_scope",
            "call_attribute_guard",
            "rebound_flag",
            "unimported_flag",
            "non_portable_module",
            "side_effect_module",
            "shadows_builtin",
            "wildcard_import",
            "collides_with_module_name",
            "relative_flag_import",
            "conditional_flag_write",
            "deleted_flag",
            "match_capture",
        ],
    )
    def test_BlockNotOnlyStdlibImports_NoViolation(
        self, tmp_path: Path, source: str
    ) -> None:
        target = _module(tmp_path, source)
        assert list(check_stdlib_type_checking_import(target, source)) == []

    @pytest.mark.parametrize(
        "pyproject",
        [
            '[project]\nname = "pkg"\nrequires-python = ">=3.13"\n',
            '[project]\nname = "pkg"\n',
            '[project]\nrequires-python = ">=3.14"\n[tool.ruff]\ntarget-version = "py312"\n',
            '[project\nrequires-python = ">=3.14"\n',
        ],
        ids=["requires_313", "no_target", "ruff_target_wins", "malformed_toml"],
    )
    def test_TargetBelow314_NoViolation(self, tmp_path: Path, pyproject: str) -> None:
        target = _module(tmp_path, _STDLIB_BLOCK, pyproject)
        assert list(check_stdlib_type_checking_import(target, _STDLIB_BLOCK)) == []

    @pytest.mark.parametrize(
        "pyproject",
        [
            '[project]\nname = "pkg"\n[tool.ruff]\ntarget-version = "py314"\n',
            '[project]\nname = "pkg"\nrequires-python = ">3.14"\n',
            '[project]\nname = "pkg"\nrequires-python = "~=3.14"\n',
        ],
        ids=["ruff_target", "strict_bound", "compatible_release"],
    )
    def test_Target314_FlagsViolation(self, tmp_path: Path, pyproject: str) -> None:
        target = _module(tmp_path, _STDLIB_BLOCK, pyproject)
        violations = list(check_stdlib_type_checking_import(target, _STDLIB_BLOCK))
        assert [v.line for v in violations] == [3]

    def test_LoneCarriageReturnPyproject_ReadsItsTarget(self, tmp_path: Path) -> None:
        target = _module(tmp_path, _STDLIB_BLOCK)
        _ = (tmp_path / "pyproject.toml").write_bytes(
            b'[project]\rname = "pkg"\rrequires-python = ">=3.14"\r'
        )
        violations = list(check_stdlib_type_checking_import(target, _STDLIB_BLOCK))
        assert [v.line for v in violations] == [3]

    def test_NonUtf8Pyproject_ReadsAsNoTarget(self, tmp_path: Path) -> None:
        target = _module(tmp_path, _STDLIB_BLOCK)
        _ = (tmp_path / "pyproject.toml").write_bytes(
            b'[project]\nrequires-python = ">=3.14"\n# \xff\n'
        )
        assert list(check_stdlib_type_checking_import(target, _STDLIB_BLOCK)) == []


def _module(tmp_path: Path, source: str, pyproject: str = _PY314) -> Path:
    _ = (tmp_path / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    target = tmp_path / "src" / "pkg" / "mod.py"
    target.parent.mkdir(parents=True)
    _ = target.write_text(source, encoding="utf-8")
    return target
