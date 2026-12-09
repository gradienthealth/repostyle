from pathlib import Path

import pytest

from repostyle.rules import (
    RS_FINAL_CONSTANT,
    check_final_constant,
    fix_final_constant,
)
from repostyle.runner import fix_path, lint_path

_PY = Path("src/pkg/mod.py")


class TestFixFinalConstantRewrites:
    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            pytest.param(
                "LIMIT = 3\n",
                "from typing import Final\n\nLIMIT: Final = 3\n",
                id="bare-module-unannotated",
            ),
            pytest.param(
                "LIMIT: int = 3\n",
                "from typing import Final\n\nLIMIT: Final[int] = 3\n",
                id="bare-module-annotated",
            ),
            pytest.param(
                '"""Docstring."""\n\nfrom __future__ import annotations\n\nLIMIT = 3\n',
                '"""Docstring."""\n\nfrom __future__ import annotations\n\n'
                + "from typing import Final\n\nLIMIT: Final = 3\n",
                id="after-docstring-and-future",
            ),
            pytest.param(
                "#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\nLIMIT = 3\n",
                "#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\n"
                + "from typing import Final\n\nLIMIT: Final = 3\n",
                id="preserves-shebang-and-coding",
            ),
            pytest.param(
                "# comment\n# coding: latin-1\nLIMIT = 3\n",
                "# comment\n# coding: latin-1\n"
                + "from typing import Final\n\nLIMIT: Final = 3\n",
                id="preserves-line2-coding-after-plain-comment",
            ),
            pytest.param(
                '"""doc"""\n# coding: latin-1\nLIMIT = 3\n',
                '"""doc"""\n# coding: latin-1\n\n'
                + "from typing import Final\n\nLIMIT: Final = 3\n",
                id="preserves-line2-coding-after-docstring",
            ),
            pytest.param(
                "from typing import Final\n\nLIMIT = 3\nPORTS: tuple[int, ...] = (80,)\n",
                "from typing import Final\n\n"
                + "LIMIT: Final = 3\nPORTS: Final[tuple[int, ...]] = (80,)\n",
                id="reuses-runtime-typing-final",
            ),
            pytest.param(
                "from typing_extensions import Final\n\nLIMIT = 3\n",
                "from typing_extensions import Final\n\nLIMIT: Final = 3\n",
                id="reuses-runtime-typing-extensions-final",
            ),
            pytest.param(
                "from typing import Final as F\n\nLIMIT = 3\nCOUNT: int = 1\n",
                "from typing import Final as F\n\nLIMIT: F = 3\nCOUNT: F[int] = 1\n",
                id="reuses-aliased-runtime-final",
            ),
            pytest.param(
                "import typing\n\nLIMIT = 3\nCOUNT: int = 1\n",
                "import typing\n\n"
                + "LIMIT: typing.Final = 3\nCOUNT: typing.Final[int] = 1\n",
                id="reuses-qualified-typing",
            ),
            pytest.param(
                "import typing as t\n\nLIMIT = 3\n",
                "import typing as t\n\nLIMIT: t.Final = 3\n",
                id="reuses-aliased-qualified-typing",
            ),
            pytest.param(
                "from typing import NamedTuple\n\nLIMIT = 3\n",
                "from typing import Final, NamedTuple\n\nLIMIT: Final = 3\n",
                id="merges-into-existing-from-typing",
            ),
            pytest.param(
                "from typing import (\n    Any,\n    NamedTuple,\n)\n\nLIMIT = 3\n",
                "from typing import (\n    Any,\n    Final,\n    NamedTuple,\n)\n\n"
                + "LIMIT: Final = 3\n",
                id="merges-into-multiline-from-typing",
            ),
            pytest.param(
                "from typing import Any as MyAny\n\nLIMIT = 3\n",
                "from typing import Final\n\nfrom typing import Any as MyAny\n\n"
                + "LIMIT: Final = 3\n",
                id="does-not-merge-into-alias-only-typing-import",
            ),
            pytest.param(
                "from typing import (\n    Any,\n    Optional)\n\nLIMIT = 3\n",
                "from typing import Final\n\n"
                + "from typing import (\n    Any,\n    Optional)\n\n"
                + "LIMIT: Final = 3\n",
                id="ambiguous-multiline-closing-paren-inserts-separate-import",
            ),
            pytest.param(
                "import re\nfrom pathlib import Path\n\nfrom pkg import x\n\nLIMIT = 3\n",
                "from typing import Final\n\n"
                + "import re\nfrom pathlib import Path\n\nfrom pkg import x\n\n"
                + "LIMIT: Final = 3\n",
                id="inserts-separate-import-leaving-sort-to-formatter",
            ),
            pytest.param(
                's = """x\u2028hello there"""\nCOUNT = 1\n',
                "from typing import Final\n\n"
                + 's = """x\u2028hello there"""\nCOUNT: Final = 1\n',
                id="unicode-line-separator-in-string-preserves-offsets",
            ),
            pytest.param(
                's = "a\x0cb\u2029c\x85d"\nCOUNT = 1\n',
                'from typing import Final\n\ns = "a\x0cb\u2029c\x85d"\nCOUNT: Final = 1\n',
                id="form-feed-and-nel-in-string-preserve-offsets",
            ),
            pytest.param(
                "from typing import TYPE_CHECKING\n\n"
                + "if TYPE_CHECKING:\n    from typing import Final\n\n"
                + "LIMIT = 3\n",
                "from typing import TYPE_CHECKING, Final\n\n"
                + "if TYPE_CHECKING:\n    from typing import Final\n\n"
                + "LIMIT: Final = 3\n",
                id="type-checking-final-above-constant-merges-runtime-import",
            ),
            pytest.param(
                "if TYPE_CHECKING:\n    from typing import Final\n\nLIMIT = 3\n",
                "from typing import Final\n\n"
                + "if TYPE_CHECKING:\n    from typing import Final\n\n"
                + "LIMIT: Final = 3\n",
                id="type-checking-final-without-typing-import-inserts-runtime",
            ),
            pytest.param(
                "LIMIT: (\n    int | str\n) = 3\n",
                "from typing import Final\n\nLIMIT: Final[\n    int | str\n] = 3\n",
                id="parenthesized-explicit-type",
            ),
            pytest.param(
                "LIMIT = 3  # type: ignore[misc]\n",
                "from typing import Final\n\nLIMIT: Final = 3  # type: ignore[misc]\n",
                id="preserves-type-ignore-comment",
            ),
        ],
    )
    def test_FixableSource_RewritesAndIsIdempotent(
        self, source: str, expected: str
    ) -> None:
        fixed = fix_final_constant(_PY, source)
        assert fixed == expected
        assert list(check_final_constant(_PY, fixed)) == []
        assert fix_final_constant(_PY, fixed) == fixed


class TestFixFinalConstantWithheld:
    @pytest.mark.parametrize(
        "source",
        [
            pytest.param("LIMIT = 3  # type: int\n", id="type-comment"),
            pytest.param(
                'LIMIT: (int, str) = (1, "a")\n', id="tuple-annotation-unwrappable"
            ),
            pytest.param(
                "Final = object\nLIMIT = 3\n", id="shadowed-final-without-typing"
            ),
            pytest.param(
                '"""doc"""; COUNT = 1\n', id="docstring-shares-line-with-constant"
            ),
            pytest.param(
                "from __future__ import annotations; COUNT = 1\n",
                id="future-import-shares-line-with-constant",
            ),
            pytest.param(
                "LIMIT = 3\n# coding: latin-1\n",
                id="coding-comment-below-constant-on-line-2",
            ),
            pytest.param(
                "X = 1\nfrom typing import Final\n",
                id="late-unconditional-final-import",
            ),
        ],
    )
    def test_UnfixableStatement_ReportedWithoutRewrite(self, source: str) -> None:
        violations = list(check_final_constant(_PY, source))
        assert len(violations) == 1
        assert violations[0].rule == RS_FINAL_CONSTANT
        assert fix_final_constant(_PY, source) == source


class TestFixFinalConstantSuppressions:
    def test_LineSuppression_LeavesSuppressedConstantAndFixesSibling(
        self, tmp_path: Path
    ) -> None:
        source = "KEPT = 1  # style: ignore[RS081]\nFIXED = 2\n"
        target = _write_project(tmp_path, source)
        assert fix_path(target, {RS_FINAL_CONSTANT}) is True
        updated = target.read_text(encoding="utf-8")
        assert updated == (
            "from typing import Final\n\n"
            + "KEPT = 1  # style: ignore[RS081]\n"
            + "FIXED: Final = 2\n"
        )
        assert list(lint_path(target, {RS_FINAL_CONSTANT})) == []
        assert fix_path(target, {RS_FINAL_CONSTANT}) is False

    def test_OnlySuppressedConstant_AddsNoUnusedImport(self, tmp_path: Path) -> None:
        source = "KEPT = 1  # style: ignore[RS081]\n"
        target = _write_project(tmp_path, source)
        assert fix_path(target, {RS_FINAL_CONSTANT}) is False
        assert target.read_text(encoding="utf-8") == source

    def test_BlockSuppression_LeavesStatementUntouched(self, tmp_path: Path) -> None:
        source = "# style: ignore-block[RS081]\nKEPT = (\n    1,\n    2,\n)\n"
        target = _write_project(tmp_path, source)
        assert fix_path(target, {RS_FINAL_CONSTANT}) is False
        assert target.read_text(encoding="utf-8") == source
        assert list(lint_path(target, {RS_FINAL_CONSTANT})) == []

    def test_FileSuppression_LeavesFileUntouched(self, tmp_path: Path) -> None:
        source = "# style: ignore-file[RS081]\nKEPT = 1\n"
        target = _write_project(tmp_path, source)
        assert fix_path(target, {RS_FINAL_CONSTANT}) is False
        assert target.read_text(encoding="utf-8") == source
        assert list(lint_path(target, {RS_FINAL_CONSTANT})) == []


def _write_project(tmp_path: Path, source: str) -> Path:
    _ = (tmp_path / "pyproject.toml").write_text(
        f'[tool.repostyle]\nselect = ["{RS_FINAL_CONSTANT}"]\n', encoding="utf-8"
    )
    target = tmp_path / "x.py"
    _ = target.write_text(source, encoding="utf-8")
    return target
