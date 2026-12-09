from pathlib import Path

import pytest

from repostyle.rules import (
    RS_STDLIB_TYPE_CHECKING_IMPORT,
    check_stdlib_type_checking_import,
    fix_stdlib_type_checking_import,
)
from repostyle.runner import fix_path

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
        ],
        ids=["requires_313", "no_target", "ruff_target_wins"],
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


class TestFixStdlibTypeCheckingImport:
    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            pytest.param(
                _STDLIB_BLOCK,
                "from typing import TYPE_CHECKING\n\n"
                + "from collections.abc import Iterator\n",
                id="single_import",
            ),
            pytest.param(
                "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
                + "    # Used in signatures.\n    import datetime\n\n    from pathlib import (\n"
                + "        Path,\n    )\n\nX: int = 1\n",
                "from typing import TYPE_CHECKING\n\n"
                + "# Used in signatures.\nimport datetime\n\nfrom pathlib import (\n"
                + "    Path,\n)\n\nX: int = 1\n",
                id="comments_and_continuation",
            ),
            pytest.param(
                "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING: import datetime\n",
                "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING: import datetime\n",
                id="same_line_body_untouched",
            ),
            pytest.param(
                "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
                + "    import datetime\n\n    # Trailing note.\nX = 1\n",
                "from typing import TYPE_CHECKING\n\n"
                + "import datetime\n\n# Trailing note.\nX = 1\n",
                id="trailing_suite_comment",
            ),
            pytest.param(
                'S = "\u2028"\nkeep = 1\nfrom typing import TYPE_CHECKING\n'
                + "if TYPE_CHECKING:\n    import datetime\n",
                'S = "\u2028"\nkeep = 1\nfrom typing import TYPE_CHECKING\n'
                + "import datetime\n",
                id="unicode_line_separator_in_string",
            ),
            pytest.param(
                "from typing import TYPE_CHECKING\r\n\r\nif TYPE_CHECKING:\r\n"
                + "    import datetime\r\n",
                "from typing import TYPE_CHECKING\r\n\r\nimport datetime\r\n",
                id="crlf",
            ),
        ],
    )
    def test_FlaggedBlock_HoistsItsImports(
        self, tmp_path: Path, source: str, expected: str
    ) -> None:
        target = _module(tmp_path, source)
        assert fix_stdlib_type_checking_import(target, source) == expected

    @pytest.mark.parametrize(
        "source",
        [
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n\timport datetime\n",
            "from typing import TYPE_CHECKING\n\nif (\n    TYPE_CHECKING\n):\n"
            + "    import datetime\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:  # Why.\n"
            + "    import datetime\n",
        ],
        ids=["tab_indent", "multiline_header", "header_comment"],
    )
    def test_UnusualLayout_FlaggedButLeftForAPerson(
        self, tmp_path: Path, source: str
    ) -> None:
        target = _module(tmp_path, source)
        assert len(list(check_stdlib_type_checking_import(target, source))) == 1
        assert fix_stdlib_type_checking_import(target, source) == source

    def test_SkippedLine_LeavesBlock(self, tmp_path: Path) -> None:
        target = _module(tmp_path, _STDLIB_BLOCK)
        fixed = fix_stdlib_type_checking_import(target, _STDLIB_BLOCK, frozenset({3}))
        assert fixed == _STDLIB_BLOCK

    def test_FixPath_RewritesFileAndSecondRunIsStable(self, tmp_path: Path) -> None:
        target = _module(tmp_path, _STDLIB_BLOCK)
        _ = fix_path(target, frozenset({RS_STDLIB_TYPE_CHECKING_IMPORT}))
        once = target.read_text(encoding="utf-8")
        _ = fix_path(target, frozenset({RS_STDLIB_TYPE_CHECKING_IMPORT}))
        assert "if TYPE_CHECKING" not in once
        assert target.read_text(encoding="utf-8") == once


def _module(tmp_path: Path, source: str, pyproject: str = _PY314) -> Path:
    _ = (tmp_path / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    target = tmp_path / "src" / "pkg" / "mod.py"
    target.parent.mkdir(parents=True)
    _ = target.write_text(source, encoding="utf-8")
    return target
