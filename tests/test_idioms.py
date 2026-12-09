from pathlib import Path

import pytest

from repostyle.rules import (
    FIXABLE_RULES,
    RS_DELETED_PARAMETER,
    RS_RANGE_LEN_REINDEX,
    Severity,
    check_deleted_parameter,
    check_range_len_reindex,
    run_rule,
    severity_of,
)


class TestCheckDeletedParameter:
    @pytest.mark.parametrize(
        ("source", "expected_name"),
        [
            pytest.param("def f(x):\n    del x\n", "x", id="plain-parameter"),
            pytest.param(
                'def f(x):\n    """Docstring."""\n    del x\n',
                "x",
                id="after-docstring",
            ),
            pytest.param("def f(x, /):\n    del x\n", "x", id="positional-only"),
            pytest.param("def f(*, x):\n    del x\n", "x", id="keyword-only"),
            pytest.param("def f(*args):\n    del args\n", "args", id="vararg"),
            pytest.param("def f(**kwargs):\n    del kwargs\n", "kwargs", id="kwarg"),
            pytest.param(
                "class C:\n    def m(self):\n        del self\n",
                "self",
                id="method-self",
            ),
            pytest.param(
                "class C:\n    @classmethod\n    def m(cls):\n        del cls\n",
                "cls",
                id="classmethod-cls",
            ),
            pytest.param(
                "class C:\n    def m(self, x):\n        del x\n",
                "x",
                id="method-parameter",
            ),
            pytest.param("async def f(x):\n    del x\n", "x", id="async-def"),
            pytest.param(
                "def outer(a):\n    def inner(b):\n        del b\n    return inner\n",
                "b",
                id="nested-function",
            ),
            pytest.param(
                "def f(_x):\n    del _x\n",
                "_x",
                id="already-underscored-parameter",
            ),
        ],
    )
    def test_LeadingParameterDelete_FlagsViolation(
        self, source: str, expected_name: str
    ) -> None:
        violations = list(check_deleted_parameter(Path("src/x.py"), source))
        assert len(violations) == 1
        assert violations[0].rule == RS_DELETED_PARAMETER
        assert f"parameter '{expected_name}' is unused" in violations[0].message

    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            pytest.param(
                "def f(a, b):\n    del a, b\n",
                [(2, 9, "a"), (2, 12, "b")],
                id="multi-target",
            ),
            pytest.param(
                "def f(a, b):\n    del (\n        a,\n        b,\n    )\n",
                [(3, 9, "a"), (4, 9, "b")],
                id="parenthesized-multiline",
            ),
            pytest.param(
                "def f(a, b):\n    del a\n    del b\n    return 1\n",
                [(2, 9, "a"), (3, 9, "b")],
                id="consecutive-leading-deletes",
            ),
            pytest.param(
                "class C:\n    def m(self, a):\n        del a, self.x\n",
                [(3, 13, "a")],
                id="mixed-with-attribute-after",
            ),
            pytest.param(
                "class C:\n    def m(self, a):\n        del self.x, a\n",
                [(3, 21, "a")],
                id="mixed-with-attribute-before",
            ),
            pytest.param(
                "def outer(a):\n"
                + "    del a\n"
                + "    def inner(b):\n"
                + "        del b\n"
                + "    return inner\n",
                [(2, 9, "a"), (4, 13, "b")],
                id="outer-and-nested",
            ),
        ],
    )
    def test_MultipleTargetsAndScopes_ReportEachParameterAtTarget(
        self, source: str, expected: list[tuple[int, int, str]]
    ) -> None:
        violations = list(check_deleted_parameter(Path("src/x.py"), source))
        assert [(v.line, v.col) for v in violations] == [
            (line, col) for line, col, _ in expected
        ]
        assert all(v.rule == RS_DELETED_PARAMETER for v in violations)
        assert [
            f"parameter '{name}' is unused" in v.message
            for v, (_, _, name) in zip(violations, expected, strict=True)
        ] == [True] * len(expected)

    def test_ViolationMessage_ExplainsRemovalAndUnderscoreRename(self) -> None:
        violations = list(
            check_deleted_parameter(Path("src/x.py"), "def f(item):\n    del item\n")
        )
        message = violations[0].message
        assert "unused" in message
        assert "remove it" in message
        assert "leading underscore" in message
        assert "ruff ARG" in message

    def test_TestFile_IsChecked(self) -> None:
        source = "def test_Example_Checks(fixture):\n    del fixture\n"
        violations = list(check_deleted_parameter(Path("tests/test_x.py"), source))
        assert [(v.line, v.col, v.rule) for v in violations] == [
            (2, 9, RS_DELETED_PARAMETER)
        ]

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "class C:\n    def m(self):\n        del self.x\n",
                id="attribute-target",
            ),
            pytest.param(
                "def f(mapping, key):\n    del mapping[key]\n",
                id="subscript-target",
            ),
            pytest.param(
                "def f(x):\n    y = x\n    del x\n    return y\n",
                id="later-in-body-after-assignment",
            ),
            pytest.param(
                "def f(x):\n    pass\n    del x\n",
                id="later-in-body-after-pass",
            ),
            pytest.param(
                'def f(x):\n    f"not a docstring"\n    del x\n',
                id="after-fstring-expression",
            ),
            pytest.param(
                'def f(x):\n    """Docstring."""\n    "second string"\n    del x\n',
                id="after-second-string-expression",
            ),
            pytest.param(
                "class C:\n"
                + "    def m(self, key):\n"
                + "        del self.cache[key]\n"
                + "        del key\n",
                id="after-subscript-delete",
            ),
            pytest.param(
                "def outer(a):\n    def inner(b):\n        del a\n    return inner\n",
                id="nested-deletes-outer-parameter",
            ),
            pytest.param(
                "def f(a):\n    del other\n",
                id="non-parameter-name",
            ),
            pytest.param(
                "def f(a):\n    del other\n    del a\n",
                id="after-non-parameter-delete",
            ),
            pytest.param(
                "def f():\n    del x\n",
                id="parameterless-function",
            ),
            pytest.param(
                'def f(x):\n    """Docstring only."""\n',
                id="docstring-only-body",
            ),
            pytest.param(
                "x = 1\ndel x\n",
                id="module-level-delete",
            ),
        ],
    )
    def test_NonLeadingOrNonParameterDelete_NoViolation(self, source: str) -> None:
        assert list(check_deleted_parameter(Path("src/x.py"), source)) == []

    def test_NonPythonFile_NotChecked(self) -> None:
        source = "def f(x):\n    del x\n"
        assert list(check_deleted_parameter(Path("README.md"), source)) == []

    def test_RegistryEntry_DispatchesAsNonFixableWarning(self) -> None:
        violations = list(
            run_rule(RS_DELETED_PARAMETER, Path("src/x.py"), "def f(x):\n    del x\n")
        )
        assert len(violations) == 1
        assert violations[0].rule == RS_DELETED_PARAMETER
        assert severity_of(RS_DELETED_PARAMETER) is Severity.WARNING
        assert RS_DELETED_PARAMETER not in FIXABLE_RULES


class TestCheckRangeLenReindex:
    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "for i in range(len(rows)):\n    process(rows[i])\n",
                id="plain-reindex",
            ),
            pytest.param(
                "for i in range(len(rows)):\n    a = rows[i]\n    b = rows[i]\n",
                id="reindexed-twice",
            ),
            pytest.param(
                "for i in range(len(self.rows)):\n    process(self.rows[i])\n",
                id="attribute-sequence",
            ),
            pytest.param(
                "async def f():\n"
                + "    async for i in range(len(rows)):\n"
                + "        process(rows[i])\n",
                id="async-for",
            ),
            pytest.param(
                "for j in range(len(items)):\n"
                + "    for i in range(len(rows)):\n"
                + "        process(rows[i])\n",
                id="nested-inner",
            ),
        ],
    )
    def test_ReindexLoop_FlagsViolation(self, source: str) -> None:
        violations = list(check_range_len_reindex(Path("src/x.py"), source))
        assert len(violations) == 1
        assert violations[0].rule == RS_RANGE_LEN_REINDEX

    def test_ReindexLoop_NamesTheSequence(self) -> None:
        source = "for i in range(len(rows)):\n    process(rows[i])\n"
        violations = list(check_range_len_reindex(Path("src/x.py"), source))
        assert "`rows`" in violations[0].message

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "for i in range(len(rows)):\n    process(i)\n",
                id="index-passed-to-call",
            ),
            pytest.param(
                "for i in range(len(rows)):\n    process(rows[i + 1])\n",
                id="index-in-arithmetic",
            ),
            pytest.param(
                "for i in range(len(rows)):\n    process(rows[i], cols[i])\n",
                id="indexes-a-second-sequence",
            ),
            pytest.param(
                "for i in range(len(rows)):\n    process(rows[i], i)\n",
                id="index-also-used-bare",
            ),
            pytest.param(
                "for i in range(len(rows)):\n    pass\n",
                id="index-unused",
            ),
            pytest.param(
                "for i in range(len(rows) - 1):\n    process(rows[i])\n",
                id="range-not-bare-len",
            ),
            pytest.param(
                "for i in range(0, len(rows)):\n    process(rows[i])\n",
                id="range-two-args",
            ),
            pytest.param(
                "for row in rows:\n    process(row)\n",
                id="already-direct",
            ),
            pytest.param(
                "for i, row in enumerate(rows):\n    process(rows[i])\n",
                id="tuple-target",
            ),
        ],
    )
    def test_LoopNeedingIndex_NoViolation(self, source: str) -> None:
        assert list(check_range_len_reindex(Path("src/x.py"), source)) == []

    def test_NonPythonFile_NotChecked(self) -> None:
        source = "for i in range(len(rows)):\n    process(rows[i])\n"
        assert list(check_range_len_reindex(Path("README.md"), source)) == []
