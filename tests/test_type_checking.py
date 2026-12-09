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
            "import typing\n\nif typing.TYPE_CHECKING:\n    import os\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    import os.path\n    from pathlib import Path\n",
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
            + "    import os\nelse:\n    os = None\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    from __future__ import annotations\n",
            "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
            + "    import os\n    X = 1\n",
            "from typing import TYPE_CHECKING\n\n\ndef f() -> None:\n"
            + "    if TYPE_CHECKING:\n        import os\n",
        ],
        ids=[
            "mixed_with_first_party",
            "relative_import",
            "else_branch",
            "future_import",
            "non_import_statement",
            "function_scope",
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

    def test_RuffTarget314_FlagsViolation(self, tmp_path: Path) -> None:
        pyproject = '[project]\nname = "pkg"\n[tool.ruff]\ntarget-version = "py314"\n'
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
                + "    # Used in signatures.\n    import os\n\n    from pathlib import (\n"
                + "        Path,\n    )\n\nX: int = 1\n",
                "from typing import TYPE_CHECKING\n\n"
                + "# Used in signatures.\nimport os\n\nfrom pathlib import (\n"
                + "    Path,\n)\n\nX: int = 1\n",
                id="comments_and_continuation",
            ),
            pytest.param(
                "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING: import os\n",
                "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING: import os\n",
                id="same_line_body_untouched",
            ),
        ],
    )
    def test_FlaggedBlock_HoistsItsImports(
        self, tmp_path: Path, source: str, expected: str
    ) -> None:
        target = _module(tmp_path, source)
        assert fix_stdlib_type_checking_import(target, source) == expected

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
