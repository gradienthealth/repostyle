import sys
from pathlib import Path

import pytest

from repostyle.rules import RS_DEEPLY_NESTED_TYPE, check_deeply_nested_type


class TestCheckDeeplyNestedType:
    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "def f(rows: list[tuple[str, list[int]]]) -> None: ...\n",
                id="parameter",
            ),
            pytest.param(
                "def f() -> dict[str, tuple[int, list[str]]]: ...\n", id="return"
            ),
            pytest.param(
                "cache: list[tuple[int, int, list[str]]] = []\n", id="variable"
            ),
            pytest.param(
                "from typing import TypeAlias\n"
                "Alias: TypeAlias = dict[str, tuple[int, list[str]]]\n",
                id="type-alias-value",
            ),
            pytest.param(
                "import typing\n"
                "Alias: typing.TypeAlias = dict[str, tuple[int, list[str]]]\n",
                id="dotted-type-alias-value",
            ),
            pytest.param(
                "from typing import Final\n"
                "DEEP: Final[dict[str, tuple[int, list[str]]]] = {}\n",
                id="final-wrapping-too-deep-type",
            ),
            pytest.param(
                "import typing\nDEEP: typing.Final[list[tuple[str, list[int]]]] = []\n",
                id="qualified-final-wrapping-too-deep-type",
            ),
            pytest.param(
                "from typing import Final as F\n"
                "DEEP: F[dict[str, tuple[int, list[str]]]] = {}\n",
                id="aliased-final-wrapping-too-deep-type",
            ),
            pytest.param(
                "from typing import Final\n"
                "def f() -> None:\n"
                "    class Final:\n        pass\n"
                "    value: Final[list[list[int]]] = []\n",
                id="locally-shadowed-final-class",
            ),
            pytest.param(
                "from typing import Final as F\n"
                "def f(F: object) -> None:\n"
                "    value: F[list[list[int]]] = []\n",
                id="parameter-shadowed-final-alias",
            ),
            pytest.param(
                "from typing import Final\n"
                "class C:\n"
                "    Final = Custom\n"
                "    x: Final[list[list[int]]] = []\n"
                "    def m(self) -> None:\n"
                "        y: Final[list[list[int]]] = []\n",
                id="class-shadowed-final-still-unwraps-in-method",
            ),
        ],
    )
    def test_NestedAnnotation_FlagsViolation(self, source: str) -> None:
        violations = list(check_deeply_nested_type(Path("src/x.py"), source))
        assert len(violations) == 1
        assert violations[0].rule == RS_DEEPLY_NESTED_TYPE

    def test_DeeperNesting_ReportsItsDepth(self) -> None:
        source = "def f() -> list[list[dict[str, list[list]]]]: ...\n"
        violations = list(check_deeply_nested_type(Path("src/x.py"), source))
        assert len(violations) == 1
        assert "4 levels" in violations[0].message

    def test_FinalWrappedTooDeep_ReportsInnerDepthNotIncludingFinal(self) -> None:
        source = (
            "from typing import Final\n"
            "DEEP: Final[dict[str, tuple[int, list[str]]]] = {}\n"
        )
        violations = list(check_deeply_nested_type(Path("src/x.py"), source))
        assert len(violations) == 1
        assert "3 levels" in violations[0].message

    @pytest.mark.skipif(
        sys.version_info < (3, 12),
        reason="the PEP 695 `type` statement parses only on 3.12+",
    )
    def test_Pep695TypeAlias_FlagsViolation(self) -> None:
        source = "type Alias = dict[str, tuple[int, list[str]]]\n"
        violations = list(check_deeply_nested_type(Path("src/x.py"), source))
        assert len(violations) == 1
        assert violations[0].rule == RS_DEEPLY_NESTED_TYPE

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param("def f(x: dict[str, int]) -> None: ...\n", id="one-level"),
            pytest.param(
                "def f(x: dict[str, list[int]]) -> None: ...\n", id="two-level-idiom"
            ),
            pytest.param(
                "def f() -> Iterator[tuple[int, str]]: ...\n", id="iterator-of-tuple"
            ),
            pytest.param("def f(x: int) -> str: ...\n", id="unsubscripted"),
            pytest.param(
                "from typing import TypeAlias\n"
                "Alias: TypeAlias = dict[str, list[int]]\n",
                id="two-level-alias",
            ),
            pytest.param(
                "from typing import Final\n"
                "PACKAGE_RULES: Final[dict[str, tuple[PackageCheck, ...]]] = {}\n",
                id="final-package-rules-two-levels",
            ),
            pytest.param(
                "import typing\n"
                "PACKAGE_RULES: typing.Final[dict[str, tuple[int, ...]]] = {}\n",
                id="qualified-final-two-levels",
            ),
            pytest.param(
                "from typing import Final as F\n"
                "PACKAGE_RULES: F[dict[str, tuple[int, ...]]] = {}\n",
                id="aliased-final-two-levels",
            ),
            pytest.param(
                "import typing_extensions as te\n"
                "PACKAGE_RULES: te.Final[dict[str, tuple[int, ...]]] = {}\n",
                id="typing-extensions-aliased-final-two-levels",
            ),
            pytest.param(
                "PACKAGE_RULES: Final[dict[str, tuple[int, ...]]] = {}\n",
                id="unimported-final-two-levels",
            ),
            pytest.param(
                "def f() -> None:\n"
                "    from typing import Final as F\n"
                "    value: F[list[list[int]]] = []\n",
                id="local-final-alias-inside-function",
            ),
            pytest.param(
                "def f() -> None:\n"
                "    import typing as t\n"
                "    value: t.Final[list[list[int]]] = []\n",
                id="local-qualified-typing-inside-function",
            ),
            pytest.param(
                "def outer() -> None:\n"
                "    from typing import Final as F\n"
                "    def inner() -> None:\n"
                "        value: F[list[list[int]]] = []\n",
                id="nested-function-inherits-enclosing-final-alias",
            ),
        ],
    )
    def test_ShallowAnnotation_NoViolation(self, source: str) -> None:
        assert list(check_deeply_nested_type(Path("src/x.py"), source)) == []

    def test_NonPythonFile_NotChecked(self) -> None:
        source = "def f(rows: list[list[int]]) -> None: ...\n"
        assert list(check_deeply_nested_type(Path("README.md"), source)) == []
