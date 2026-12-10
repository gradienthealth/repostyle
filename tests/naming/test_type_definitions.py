import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from repostyle.rules import (
    RS_DUPLICATE_TYPE_DEFINITION,
    check_duplicate_type_definition,
)
from repostyle.runner import lint_package

_TreeWriter = Callable[..., list[tuple[Path, str]]]

# A `type` statement is a SyntaxError before 3.12, so no module holds one there
_REQUIRES_PEP695 = pytest.mark.skipif(
    sys.version_info < (3, 12), reason="PEP 695 syntax requires Python 3.12+"
)


class TestCheckDuplicateTypeDefinition:
    @pytest.mark.parametrize(
        ("first", "second"),
        [
            pytest.param(
                "type _Row = Mapping[str, Any]\n",
                "type _Record = Mapping[str, Any]\n",
                marks=_REQUIRES_PEP695,
            ),
            pytest.param(
                "type _Row = Mapping[str, Any]\n",
                "type _Row = Mapping[\n    str,\n    Any,\n]\n",
                marks=_REQUIRES_PEP695,
            ),
            (
                "from typing import TypeAlias\n\n_Row: TypeAlias = Mapping[str, Any]\n",
                "import typing\n\nRow: typing.TypeAlias = 'Mapping[str, Any]'\n",
            ),
            pytest.param(
                "type Row = Mapping[str, Any]\n",
                "from typing import TypeAlias\n\n_Row: TypeAlias = Mapping[str, Any]\n",
                marks=_REQUIRES_PEP695,
            ),
            pytest.param(
                'type _Row = "Mapping[str, Any]"\n',
                "from typing import TypeAlias\n\n_Row: TypeAlias = 'Mapping[str, Any]'\n",
                marks=_REQUIRES_PEP695,
            ),
            (
                "class Keep(enum.StrEnum):\n    KEEP = 'keep'\n    OTHER = 'other'\n",
                "from enum import StrEnum as S\n\n\n"
                + "class _Choice(S):\n    KEEP = 'keep'\n    OTHER = 'other'\n",
            ),
            (
                "class Keep(enum.Enum):\n    A = B = 1\n    _EXTRA = 2\n",
                "import enum as e\n\n\n"
                + "class Hold(e.Enum):\n    A = B = 1\n    _EXTRA = 2\n",
            ),
            (
                "from typing import TypeAlias\n\n_Row: TypeAlias = dict[str, int]\n",
                "_Row: 'TypeAlias' = dict[str, int]\n",
            ),
            (
                "class Mark(enum.Enum):\n    KEEP = enum.auto()\n",
                "class _Mark(enum.Enum):\n    KEEP: int = enum.auto()\n"
                + "\n    def label(self) -> str:\n        return self.name\n",
            ),
        ],
        ids=[
            "aliases-under-different-names",
            "alias-formatting",
            "type-alias-annotations",
            "type-statement-and-annotation",
            "quoted-type-statement",
            "enum-base-import-aliases",
            "chained-and-underscore-members",
            "quoted-type-alias-annotation",
            "enum-with-method",
        ],
    )
    def test_BodyDefinedInTwoModules_FlagsBoth(
        self, write_tree: _TreeWriter, first: str, second: str
    ) -> None:
        files = write_tree({"pkg/a.py": first, "pkg/sub/b.py": second})
        findings = sorted(
            (path.name, v.rule, v.line)
            for path, v in check_duplicate_type_definition(files)
        )
        assert [(name, rule) for name, rule, _ in findings] == [
            ("a.py", RS_DUPLICATE_TYPE_DEFINITION),
            ("b.py", RS_DUPLICATE_TYPE_DEFINITION),
        ]

    def test_BodyDefinedTwice_NamesTheOtherDefinition(
        self, write_tree: _TreeWriter
    ) -> None:
        files = write_tree(
            {
                "pkg/a.py": "class Keep(enum.Enum):\n    KEEP = 1\n",
                "pkg/b.py": "\n\nclass _Decision(enum.Enum):\n    KEEP = 1\n",
            }
        )
        found = {p.name: v for p, v in check_duplicate_type_definition(files)}
        assert (found["a.py"].line, found["b.py"].line) == (1, 3)
        assert "'Keep' repeats the definition of '_Decision' at src/pkg/b.py:3;" in (
            found["a.py"].message
        )

    def test_BodyDefinedInFiveModules_ListsThreeAndCountsTheRest(
        self, write_tree: _TreeWriter
    ) -> None:
        modules = {
            f"pkg/m{n}.py": "from typing import TypeAlias\n\n"
            + f"_Row{n}: TypeAlias = dict[str, int]\n"
            for n in range(5)
        }
        files = write_tree(modules)
        messages = {
            p.name: v.message for p, v in check_duplicate_type_definition(files)
        }
        assert len(messages) == 5
        assert ", and 1 more;" in messages["m0.py"]

    @pytest.mark.parametrize(
        "modules",
        [
            {
                "pkg/a.py": "class Keep(enum.Enum):\n    KEEP = 1\n",
                "pkg/b.py": "class Keep(enum.Enum):\n    KEEP = 2\n",
            },
            {
                "pkg/a.py": "class Keep(enum.Enum):\n    KEEP = 1\n",
                "pkg/b.py": "class Keep(enum.Enum):\n    KEEP = 1\n    OTHER = 2\n",
            },
            {
                "pkg/a.py": "class Keep(enum.Enum):\n    A = enum.auto()\n"
                + "    B = enum.auto()\n",
                "pkg/b.py": "class Keep(enum.Enum):\n    B = enum.auto()\n"
                + "    A = enum.auto()\n",
            },
            {
                "pkg/a.py": "class Keep(enum.Enum):\n    A = 1\n    _EXTRA = 2\n",
                "pkg/b.py": "class Keep(enum.Enum):\n    A = 1\n",
            },
            {
                "pkg/a.py": "class Keep(enum.Enum):\n    A = 1\n    if FLAG:\n"
                + "        B = 2\n",
                "pkg/b.py": "class Keep(enum.Enum):\n    A = 1\n    if FLAG:\n"
                + "        B = 2\n",
            },
            {
                "pkg/a.py": "class Keep(left.Mixin, enum.Enum):\n    A = 1\n",
                "pkg/b.py": "class Keep(right.Mixin, enum.Enum):\n    A = 1\n",
            },
            {
                "pkg/a.py": "class Keep(Mixin, enum.Enum):\n    A = 1\n",
                "pkg/b.py": "class Keep(enum.Enum, Mixin):\n    A = 1\n",
            },
            {
                "pkg/a.py": "class Meta(enum.EnumMeta):\n    A = 1\n",
                "pkg/b.py": "class Kind(enum.EnumMeta):\n    A = 1\n",
            },
            {
                "pkg/a.py": "class Keep(enum.Enum):\n    _ignore_ = ['B']\n    A = 1\n",
                "pkg/b.py": "class Keep(enum.Enum):\n    _ignore_ = ['B']\n    A = 1\n",
            },
            {
                "pkg/a.py": "class Keep(enum.Enum):\n    A = 1\n    Y, Z = 2, 3\n",
                "pkg/b.py": "class Keep(enum.Enum):\n    A = 1\n    Y, Z = 2, 3\n",
            },
            {
                "pkg/a.py": "class Keep(enum.Enum):\n    A = 1\n    try:\n"
                + "        B = 2\n    except* ValueError:\n        pass\n",
                "pkg/b.py": "class Keep(enum.Enum):\n    A = 1\n    try:\n"
                + "        B = 2\n    except* ValueError:\n        pass\n",
            },
            {
                "pkg/a.py": "class Keep(enum.Enum):\n    A = [1]\n    A[0] += 1\n",
                "pkg/b.py": "class Keep(enum.Enum):\n    A = [1]\n    A[0] += 1\n",
            },
            {
                "pkg/a.py": "class Mode(enum.Flag):\n    READ = 1\n",
                "pkg/b.py": "class Mode(enum.Enum):\n    READ = 1\n",
            },
            {
                "pkg/a.py": "class Keep:\n    KEEP = 1\n",
                "pkg/b.py": "class Hold:\n    KEEP = 1\n",
            },
            {
                "pkg/a.py": "class Base(enum.Enum):\n    def label(self) -> str: ...\n",
                "pkg/b.py": "class Root(enum.Enum):\n    def label(self) -> str: ...\n",
            },
            {
                "pkg/a.py": "from typing import TypeAlias\n\nSiteCode: TypeAlias = str\n",
                "pkg/b.py": "from typing import TypeAlias\n\nSerial: TypeAlias = str\n",
            },
            {
                "pkg/a.py": "Row: TypeAlias = Mapping[str, Any]\n",
                "pkg/b.py": "Row = Mapping[str, Any]\n",
            },
            {
                "pkg/a.py": "Row: TypeAlias = Mapping[str, Any]\n",
                "other/b.py": "Row: TypeAlias = Mapping[str, Any]\n",
            },
            {
                "pkg/a.py": "Row: TypeAlias = Mapping[str, Any]\n",
                "pkg/test_a.py": "Row: TypeAlias = Mapping[str, Any]\n",
            },
            {
                "pkg/a.py": "class Keep(enum.Enum):\n    KEEP = 1\n",
                "pkg/b.py": "def f() -> None:\n    class Keep(enum.Enum):\n"
                + "        KEEP = 1\n",
            },
        ],
        ids=[
            "different-values",
            "extra-member",
            "auto-members-reordered",
            "underscore-member-differs",
            "conditional-members",
            "same-named-bases-in-other-modules",
            "base-order",
            "enum-meta-subclasses",
            "ignored-members",
            "tuple-unpacked-members",
            "except-star-members",
            "augmented-member",
            "different-enum-bases",
            "plain-classes",
            "memberless-enums",
            "single-name-aliases",
            "unannotated-assignment",
            "separate-packages",
            "test-module",
            "nested-definition",
        ],
    )
    def test_BodyDefinedOnceInScope_NoViolation(
        self, write_tree: _TreeWriter, modules: dict[str, str]
    ) -> None:
        files = write_tree(modules)
        assert list(check_duplicate_type_definition(files)) == []

    @pytest.mark.parametrize(
        "unreadable",
        [
            "from typing import TypeAlias\n\nWide: TypeAlias = "
            + " | ".join(f"T{n}" for n in range(1200))
            + "\n",
            f"class Huge(enum.Enum):\n    A = 0x{'f' * 4000}\n",
        ],
        ids=["very-deep-alias", "integer-past-digit-limit"],
    )
    def test_UncomparableDefinition_SkippedAndLaterDuplicateReported(
        self, write_tree: _TreeWriter, unreadable: str
    ) -> None:
        files = write_tree(
            {
                "pkg/a.py": unreadable + "\n\nRow: TypeAlias = dict[str, int]\n",
                "pkg/b.py": "Row: TypeAlias = dict[str, int]\n",
            }
        )
        found = sorted(p.name for p, _ in check_duplicate_type_definition(files))
        assert found == ["a.py", "b.py"]

    def test_ModuleReachedThroughSymlink_CountsOnce(
        self, write_tree: _TreeWriter
    ) -> None:
        files = write_tree({"pkg/a.py": "class Keep(enum.Enum):\n    A = 1\n"})
        alias = files[0][0].with_name("alias.py")
        alias.symlink_to(files[0][0])
        assert (
            list(check_duplicate_type_definition([*files, (alias, files[0][1])])) == []
        )

    def test_LargeGroup_ListsThreeAndCountsTheRest(
        self, write_tree: _TreeWriter
    ) -> None:
        modules = {
            f"pkg/m{n}.py": f"class Keep{n}(enum.Enum):\n    A = 1\n" for n in range(40)
        }
        files = write_tree(modules)
        messages = [v.message for _, v in check_duplicate_type_definition(files)]
        assert len(messages) == 40
        assert all(", and 36 more;" in message for message in messages)

    @_REQUIRES_PEP695
    def test_AliasesWithDifferentTypeParameterBounds_NoViolation(
        self, write_tree: _TreeWriter
    ) -> None:
        files = write_tree(
            {
                "pkg/a.py": "type Items[T: int] = list[T]\n",
                "pkg/b.py": "type Values[T: str] = list[T]\n",
            }
        )
        assert list(check_duplicate_type_definition(files)) == []

    def test_ConfiguredScopes_ComparedSeparately(self, write_tree: _TreeWriter) -> None:
        files = write_tree(
            {
                "pkg/one/a.py": "Row: TypeAlias = Mapping[str, Any]\n",
                "pkg/two/b.py": "Row: TypeAlias = Mapping[str, Any]\n",
            },
            '[tool.repostyle]\ntype-name-scopes = ["src/pkg/*"]\n',
        )
        assert list(check_duplicate_type_definition(files)) == []

    def test_SuppressedDefinition_OnlyTheOtherReported(
        self, write_tree: _TreeWriter
    ) -> None:
        files = write_tree(
            {
                "pkg/a.py": "class Keep(enum.Enum):  # style: ignore[RS086]\n"
                + "    KEEP = 1\n",
                "pkg/b.py": "class Answer(enum.Enum):\n    KEEP = 1\n",
            }
        )
        findings = lint_package(
            [path for path, _ in files], {RS_DUPLICATE_TYPE_DEFINITION}
        )
        assert sorted(path.name for path in findings) == ["b.py"]
