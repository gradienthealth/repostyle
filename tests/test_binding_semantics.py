"""Rules that read name bindings follow Python's own binding rules."""

from collections.abc import Callable
from pathlib import Path

import pytest

from repostyle.rules import (
    RS_ARGUMENT_MUTATION,
    RS_FINAL_CONSTANT,
    RS_MUTABLE_CONTAINER_EXPOSURE,
    RS_STDLIB_TYPE_CHECKING_IMPORT,
    check_argument_mutation,
    check_final_constant,
    check_mutable_container_exposure,
    check_stdlib_type_checking_import,
)

_WritePackage = Callable[[dict[str, str]], list[tuple[Path, str]]]
_MODULE = Path("src/pkg/mod.py")
_CONSTANT = "LIMIT = 3\n"
_GUARD = (
    "from typing import TYPE_CHECKING\n\n"
    + "if TYPE_CHECKING:\n    from collections.abc import Iterator\n\n"
)


class TestModuleScopeBindings:
    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param("del LIMIT\n", id="del"),
            pytest.param("LIMIT: int\n", id="annotation-only"),
            pytest.param("type LIMIT = int\n", id="type-statement"),
            pytest.param(
                "try:\n    pass\nexcept ValueError as LIMIT:\n    pass\n",
                id="except-as",
            ),
            pytest.param("if (LIMIT := 4):\n    pass\n", id="walrus"),
            pytest.param(
                "_values = [(LIMIT := x) for x in range(3)]\n",
                id="comprehension-walrus",
            ),
            pytest.param(
                "def reset():\n    global LIMIT\n    LIMIT = 4\n",
                id="global-write-in-function",
            ),
            pytest.param(
                "match 4:\n    case LIMIT:\n        pass\n", id="match-capture"
            ),
            pytest.param(
                "match []:\n    case [*LIMIT]:\n        pass\n", id="match-star"
            ),
            pytest.param(
                "match {}:\n    case {**LIMIT}:\n        pass\n", id="match-rest"
            ),
            pytest.param("import LIMIT\n", id="import"),
            pytest.param("import LIMIT.sub\n", id="dotted-import"),
            pytest.param("import os as LIMIT\n", id="import-as"),
            pytest.param("from os import LIMIT\n", id="from-import"),
            pytest.param("for LIMIT in range(3):\n    pass\n", id="for-target"),
            pytest.param("def LIMIT():\n    pass\n", id="def"),
        ],
    )
    def test_SecondModuleBinding_ExemptsTheConstant(self, statement: str) -> None:
        source = _CONSTANT + statement
        assert list(check_final_constant(_MODULE, source)) == []

    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param(
                "_values = [LIMIT for LIMIT in range(3)]\n", id="comprehension-target"
            ),
            pytest.param("def reset():\n    LIMIT = 4\n", id="function-local"),
            pytest.param(
                "def reset():\n    global LIMIT\n", id="global-declaration-alone"
            ),
            pytest.param(
                "def outer():\n    LIMIT = 4\n\n"
                + "    def inner():\n        nonlocal LIMIT\n        LIMIT = 5\n",
                id="nonlocal-write",
            ),
            pytest.param("class Box:\n    LIMIT = 4\n", id="class-attribute"),
            pytest.param("def reset(LIMIT):\n    pass\n", id="parameter"),
            pytest.param("def reset[LIMIT]():\n    pass\n", id="type-parameter"),
            pytest.param("", id="no-second-binding"),
        ],
    )
    def test_BindingOutsideModuleScope_LeavesTheConstantFlagged(
        self, statement: str
    ) -> None:
        violations = list(check_final_constant(_MODULE, _CONSTANT + statement))
        assert [(v.rule, v.line) for v in violations] == [(RS_FINAL_CONSTANT, 1)]


class TestFileWideBindings:
    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param("def walk(Iterator):\n    pass\n", id="parameter"),
            pytest.param("def walk[Iterator]():\n    pass\n", id="type-parameter"),
            pytest.param(
                "NAMES = [Iterator for Iterator in ()]\n", id="comprehension-target"
            ),
            pytest.param("def walk():\n    del Iterator\n", id="nested-del"),
        ],
    )
    def test_OtherBindingAnywhere_KeepsTheGuard(
        self, tmp_path: Path, statement: str
    ) -> None:
        target = _module_targeting_314(tmp_path, _GUARD + statement)
        assert list(check_stdlib_type_checking_import(target, _GUARD + statement)) == []

    def test_GlobalDeclarationAlone_IsNotABinding(self, tmp_path: Path) -> None:
        source = _GUARD + "def walk():\n    global Iterator\n"
        target = _module_targeting_314(tmp_path, source)
        violations = list(check_stdlib_type_checking_import(target, source))
        assert [v.rule for v in violations] == [RS_STDLIB_TYPE_CHECKING_IMPORT]


class TestEnclosingScopeShadowing:
    def test_GlobalDeclarationAlone_DoesNotShadowTheBuiltin(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {"api.py": "def build() -> list[int]:\n    global list\n    return []\n"}
        )
        findings = list(check_mutable_container_exposure(files))
        assert [finding.rule for _, finding in findings] == [
            RS_MUTABLE_CONTAINER_EXPOSURE
        ]

    def test_GlobalWriteInFunction_ShadowsTheBuiltinModuleWide(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "api.py": "def build() -> list[int]:\n    return []\n\n\n"
                + "def reset():\n    global list\n    list = tuple\n"
            }
        )
        assert list(check_mutable_container_exposure(files)) == []


class TestParameterRebinding:
    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param("    items = []\n", id="assignment"),
            pytest.param("    items: list[int] = []\n", id="annotated-assignment"),
        ],
    )
    def test_NewValueInTheBody_ExemptsTheParameter(self, statement: str) -> None:
        source = "def add(items: list[int]) -> None:\n    items.append(1)\n" + statement
        assert list(check_argument_mutation(_MODULE, source)) == []

    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param("", id="no-binding"),
            pytest.param("    del items\n", id="del"),
            pytest.param("    items: list[int]\n", id="annotation-only"),
        ],
    )
    def test_NoNewValueInTheBody_FlagsTheMutation(self, statement: str) -> None:
        source = "def add(items: list[int]) -> None:\n    items.append(1)\n" + statement
        violations = list(check_argument_mutation(_MODULE, source))
        assert [v.rule for v in violations] == [RS_ARGUMENT_MUTATION]


class TestAttributeMutatorShadowing:
    def test_ModuleAnnotationOnly_LeavesSetattrTheBuiltin(self) -> None:
        source = (
            "setattr: object\n\n\n"
            + "def update(item):\n    setattr(item, 'value', 1)\n"
        )
        violations = list(check_argument_mutation(_MODULE, source))
        assert [(v.rule, v.line) for v in violations] == [(RS_ARGUMENT_MUTATION, 5)]

    def test_ModuleAssignment_ShadowsSetattr(self) -> None:
        source = (
            "setattr = print\n\n\n"
            + "def update(item):\n    setattr(item, 'value', 1)\n"
        )
        assert list(check_argument_mutation(_MODULE, source)) == []

    def test_NestedGlobalDeletion_LeavesSetattrTheBuiltin(self) -> None:
        source = (
            "def cleanup():\n    global setattr\n    del setattr\n\n\n"
            + "def update(item):\n    setattr(item, 'value', 1)\n"
        )
        violations = list(check_argument_mutation(_MODULE, source))
        assert [(v.rule, v.line) for v in violations] == [(RS_ARGUMENT_MUTATION, 7)]

    def test_GlobalDeclaration_SkipsTheEnclosingFunctionsBinding(self) -> None:
        source = (
            "def outer(setattr):\n"
            + "    def update(item):\n"
            + "        global setattr\n"
            + "        setattr(item, 'value', 1)\n"
            + "    return update\n"
        )
        violations = list(check_argument_mutation(_MODULE, source))
        assert [(v.rule, v.line) for v in violations] == [(RS_ARGUMENT_MUTATION, 4)]

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "def update(item):\n"
                + "    setattr: object\n"
                + "    setattr(item, 'value', 1)\n",
                id="own-body",
            ),
            pytest.param(
                "def outer():\n"
                + "    setattr: object\n"
                + "    def update(item):\n"
                + "        setattr(item, 'value', 1)\n",
                id="enclosing-function",
            ),
        ],
    )
    def test_FunctionAnnotationOnly_MakesSetattrLocal(self, source: str) -> None:
        assert list(check_argument_mutation(_MODULE, source)) == []


class TestNonlocalResolution:
    def test_ClassBodyNonlocalWrite_RebindsTheParameter(self) -> None:
        source = (
            "def update(items: list):\n"
            + "    class Replace:\n"
            + "        nonlocal items\n"
            + "        items = []\n"
            + "    items.append(1)\n"
        )
        assert list(check_argument_mutation(_MODULE, source)) == []

    def test_NonlocalBoundByAnIntermediateFunction_LeavesTheOuterParameter(
        self,
    ) -> None:
        source = (
            "def outer(items: list[int]):\n"
            + "    items.append(1)\n"
            + "    def middle(items):\n"
            + "        def inner():\n"
            + "            nonlocal items\n"
            + "            items = []\n"
        )
        violations = list(check_argument_mutation(_MODULE, source))
        assert [(v.rule, v.line) for v in violations] == [(RS_ARGUMENT_MUTATION, 2)]

    def test_NonlocalReachingTheOwner_RebindsTheParameter(self) -> None:
        source = (
            "def outer(items: list[int]):\n"
            + "    items.append(1)\n"
            + "    def inner():\n"
            + "        nonlocal items\n"
            + "        items = []\n"
        )
        assert list(check_argument_mutation(_MODULE, source)) == []


def _module_targeting_314(tmp_path: Path, source: str) -> Path:
    _ = (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "pkg"\nrequires-python = ">=3.14"\n', encoding="utf-8"
    )
    target = tmp_path / "src" / "pkg" / "mod.py"
    target.parent.mkdir(parents=True)
    _ = target.write_text(source, encoding="utf-8")
    return target
