import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from repostyle.rules import RS_DUPLICATE_TYPE_NAME, check_duplicate_type_name

_TreeWriter = Callable[..., list[tuple[Path, str]]]

# A `type` statement is a SyntaxError before 3.12, so no module holds one there
_REQUIRES_PEP695 = pytest.mark.skipif(
    sys.version_info < (3, 12), reason="PEP 695 syntax requires Python 3.12+"
)


class TestCheckDuplicateTypeName:
    @pytest.mark.parametrize(
        ("first", "second"),
        [
            ("class Clock:\n    pass\n", "class Clock:\n    pass\n"),
            pytest.param(
                "type Clock = int\n", "type Clock = int\n", marks=_REQUIRES_PEP695
            ),
            (
                "from typing import TypeAlias\n\nClock: TypeAlias = int\n",
                "import typing\n\nClock: typing.TypeAlias = int\n",
            ),
            pytest.param(
                "class Clock:\n    pass\n", "type Clock = int\n", marks=_REQUIRES_PEP695
            ),
        ],
        ids=["classes", "type-statements", "type-alias-annotations", "class-and-alias"],
    )
    def test_NameDefinedInTwoModules_FlagsBoth(
        self, write_tree: _TreeWriter, first: str, second: str
    ) -> None:
        files = write_tree({"pkg/a.py": first, "pkg/sub/b.py": second})
        findings = sorted(
            (path.name, v.rule) for path, v in check_duplicate_type_name(files)
        )
        assert findings == [
            ("a.py", RS_DUPLICATE_TYPE_NAME),
            ("b.py", RS_DUPLICATE_TYPE_NAME),
        ]

    def test_NameDefinedInTwoModules_NamesTheOtherSite(
        self, write_tree: _TreeWriter
    ) -> None:
        files = write_tree(
            {
                "pkg/a.py": "class Clock:\n    pass\n",
                "pkg/b.py": "\n\nclass Clock: ...\n",
            },
        )
        messages = {p.name: v.message for p, v in check_duplicate_type_name(files)}
        assert "'Clock' is also defined at src/pkg/b.py:3;" in messages["a.py"]
        assert "src/pkg/a.py:1;" in messages["b.py"]

    def test_NameDefinedInFiveModules_ListsThreeAndCountsTheRest(
        self, write_tree: _TreeWriter
    ) -> None:
        modules = {f"pkg/m{n}.py": "class Clock: ...\n" for n in range(5)}
        files = write_tree(modules)
        messages = {p.name: v.message for p, v in check_duplicate_type_name(files)}
        assert ", and 1 more;" in messages["m0.py"]

    @pytest.mark.parametrize(
        ("modules", "pyproject"),
        [
            ({"pkg/a.py": "class _Row: ...\n", "pkg/b.py": "class _Row: ...\n"}, ""),
            (
                {
                    "pkg/a.py": "class Clock: ...\n",
                    "pkg/test_a.py": "class Clock: ...\n",
                },
                "",
            ),
            (
                {"pkg/a.py": "class Clock: ...\n", "other/b.py": "class Clock: ...\n"},
                "",
            ),
            (
                {
                    "pkg/_grpc/stub_pb2_grpc.py": "class Servicer: ...\n",
                    "pkg/servicer.py": "from pkg._grpc import stub_pb2_grpc\n\n\n"
                    + "class Servicer(stub_pb2_grpc.Servicer): ...\n",
                },
                "",
            ),
            (
                {
                    "pkg/base.py": "class Repository: ...\n",
                    "pkg/rows.py": "from pkg import base\n\n\n"
                    + "class Repository(base.Repository[int]): ...\n",
                },
                "",
            ),
            (
                {
                    "pkg/a.py": "class Clock: ...\n",
                    "pkg/b.py": "import sys\n\nif sys.platform:\n"
                    + "    class Clock: ...\n",
                },
                "",
            ),
            (
                {
                    "pkg/one/a.py": "class InputData: ...\n",
                    "pkg/two/b.py": "class InputData: ...\n",
                },
                '[tool.repostyle]\ntype-name-scopes = ["src/pkg/*"]\n',
            ),
            (
                {
                    "one/a.py": "class InputData: ...\n",
                    "two/b.py": "class InputData: ...\n",
                },
                '[tool.repostyle]\ntype-name-scopes = ["*"]\n',
            ),
        ],
        ids=[
            "private-names",
            "test-module",
            "separate-packages",
            "subclass-of-namesake",
            "subclass-of-generic-namesake",
            "nested-definition",
            "configured-scopes",
            "scope-glob-above-packages",
        ],
    )
    def test_NameDefinedOnceInScope_NoViolation(
        self, write_tree: _TreeWriter, modules: dict[str, str], pyproject: str
    ) -> None:
        files = write_tree(modules, pyproject)
        assert list(check_duplicate_type_name(files)) == []

    def test_NestedConfigSortsFirst_EachModuleReadsItsOwn(
        self, tmp_path: Path, write_tree: _TreeWriter
    ) -> None:
        modules = {
            "components/one/a.py": "class InputData: ...\n",
            "components/two/b.py": "class InputData: ...\n",
        }
        files = write_tree(
            modules,
            '[tool.repostyle]\ntype-name-scopes = ["src/components/*"]\n',
        )
        nested = tmp_path / "src" / "aaa"
        nested.mkdir()
        _ = (nested / "pyproject.toml").write_text("", encoding="utf-8")
        _ = (nested / "x.py").write_text("", encoding="utf-8")
        assert list(check_duplicate_type_name([(nested / "x.py", ""), *files])) == []

    def test_ModulesOutsideAnyPackage_NoViolation(self, tmp_path: Path) -> None:
        _ = (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
        files: list[tuple[Path, str]] = []
        for name in ("a.py", "b.py"):
            path = tmp_path / "scripts" / name
            path.parent.mkdir(exist_ok=True)
            _ = path.write_text("class Clock: ...\n", encoding="utf-8")
            files.append((path, "class Clock: ...\n"))
        assert list(check_duplicate_type_name(files)) == []
