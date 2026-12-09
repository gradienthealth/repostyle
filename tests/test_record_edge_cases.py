from collections.abc import Callable
from pathlib import Path

import pytest

from repostyle.rules import (
    RS_RECORD_UNPACKED_TO_TUPLE,
    check_record_unpacked_to_tuple,
)

_WritePackage = Callable[[dict[str, str]], list[tuple[Path, str]]]


class TestRecordConservativeGuards:
    def test_DeepInheritanceChainLeafFirst_DoesNotHitRecursionLimit(
        self, write_package: _WritePackage
    ) -> None:
        modules: dict[str, str] = {}
        depth = 400
        for index in range(depth - 1, -1, -1):
            if index == 0:
                modules["c0.py"] = (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class C0:\n"
                    "    f0: int\n"
                    "    f1: int\n"
                )
            else:
                prev = index - 1
                modules[f"c{index}.py"] = (
                    "from dataclasses import dataclass\n"
                    f"from pkg.c{prev} import C{prev}\n\n"
                    "@dataclass(frozen=True)\n"
                    f"class C{index}(C{prev}):\n"
                    f"    g{index}: int\n"
                )
        modules["use.py"] = (
            f"from pkg.c{depth - 1} import C{depth - 1}\n\n"
            f"def read(item: C{depth - 1}):\n"
            "    return (item.f0, item.f1)\n"
        )
        files = write_package(modules)

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_SingletonCandidateFromNonMatchingModule_IsNotFlagged(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Record:\n"
                    "    first: str\n"
                    "    second: str\n"
                ),
                "other.py": "from types import SimpleNamespace as Record\n",
                "use.py": (
                    "from pkg.other import Record\n\n"
                    "def unpack(item: Record):\n"
                    "    return (item.first, item.second)\n"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    @pytest.mark.parametrize(
        "modules",
        [
            pytest.param(
                {
                    "models.py": (
                        "from dataclasses import dataclass\n\n"
                        "@dataclass(frozen=True)\n"
                        "class Record:\n"
                        "    first: str\n"
                        "    second: str\n\n"
                        "from types import SimpleNamespace as Record\n"
                    ),
                    "use.py": (
                        "from pkg.models import Record\n\n"
                        "def unpack(item: Record):\n"
                        "    return (item.first, item.second)\n"
                    ),
                },
                id="defining-module-binds-name-twice",
            ),
            pytest.param(
                {
                    "helpers.py": "VALUE = 1\n",
                    "models.py": (
                        "from dataclasses import dataclass\n"
                        "from pkg.helpers import *\n\n"
                        "@dataclass(frozen=True)\n"
                        "class Record:\n"
                        "    first: str\n"
                        "    second: str\n"
                    ),
                    "use.py": (
                        "from pkg.models import Record\n\n"
                        "def unpack(item: Record):\n"
                        "    return (item.first, item.second)\n"
                    ),
                },
                id="defining-module-has-star-import",
            ),
            pytest.param(
                {
                    "helpers.py": "VALUE = 1\n",
                    "models.py": (
                        "from dataclasses import dataclass\n\n"
                        "@dataclass(frozen=True)\n"
                        "class Record:\n"
                        "    first: str\n"
                        "    second: str\n"
                    ),
                    "use.py": (
                        "from pkg.helpers import *\n"
                        "from pkg.models import Record\n\n"
                        "def unpack(item: Record):\n"
                        "    return (item.first, item.second)\n"
                    ),
                },
                id="checked-module-has-star-import",
            ),
        ],
    )
    def test_StarImportOrReboundDefiningClass_IsNotFlagged(
        self, write_package: _WritePackage, modules: dict[str, str]
    ) -> None:
        files = write_package(modules)

        assert list(check_record_unpacked_to_tuple(files)) == []

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "from dataclasses import dataclass\n\n"
                "@dataclass(frozen=True)\n"
                "class ConditionalField:\n"
                "    first: str\n"
                "    second: str\n"
                "    if True:\n"
                "        extra: int\n\n"
                "def unpack(item: ConditionalField):\n"
                "    return (item.first, item.second)\n",
                id="nested-annassign-inside-if",
            ),
            pytest.param(
                "from dataclasses import dataclass\n\n"
                "@dataclass(frozen=True)\n"
                "class NonSimpleTarget:\n"
                "    (first): str\n"
                "    second: str\n\n"
                "def unpack(item: NonSimpleTarget):\n"
                "    return (item.first, item.second)\n",
                id="non-simple-annassign",
            ),
            pytest.param(
                "from dataclasses import dataclass\n"
                "from typing import ClassVar\n\n"
                "CV = ClassVar\n\n"
                "@dataclass(frozen=True)\n"
                "class AliasMarker:\n"
                "    tag: CV[int] = 1\n"
                "    first: str = ''\n"
                "    second: str = ''\n\n"
                "def unpack(item: AliasMarker):\n"
                "    return (item.tag, item.first, item.second)\n",
                id="field-annotation-head-bound-by-assignment",
            ),
            pytest.param(
                "from dataclasses import dataclass\n"
                "from typing import ClassVar\n\n"
                "type Alias = ClassVar[int]\n\n"
                "@dataclass(frozen=True)\n"
                "class AliasMarker:\n"
                "    tag: Alias = 1\n"
                "    first: str = ''\n"
                "    second: str = ''\n\n"
                "def unpack(item: AliasMarker):\n"
                "    return (item.tag, item.first, item.second)\n",
                id="field-annotation-head-bound-by-type-alias",
            ),
            pytest.param(
                "def dataclass(cls):\n    return cls\n\n"
                "@dataclass\n"
                "class FakeRecord:\n"
                "    first: str\n"
                "    second: str\n\n"
                "def unpack(item: FakeRecord):\n"
                "    return (item.first, item.second)\n",
                id="non-stdlib-dataclass-decorator",
            ),
            pytest.param(
                "from dataclasses import dataclass\n\n"
                "def extra(cls):\n    return cls\n\n"
                "@extra\n"
                "@dataclass(frozen=True)\n"
                "class MultiDecorated:\n"
                "    first: str\n"
                "    second: str\n\n"
                "def unpack(item: MultiDecorated):\n"
                "    return (item.first, item.second)\n",
                id="extra-decorator-on-dataclass",
            ),
            pytest.param(
                "from dataclasses import dataclass\n\n"
                "class Meta(type):\n    pass\n\n"
                "@dataclass(frozen=True)\n"
                "class WithMeta(metaclass=Meta):\n"
                "    first: str\n"
                "    second: str\n\n"
                "def unpack(item: WithMeta):\n"
                "    return (item.first, item.second)\n",
                id="metaclass-keyword-on-dataclass",
            ),
            pytest.param(
                "from dataclasses import dataclass\n\n"
                "class Generic:\n    pass\n\n"
                "@dataclass(frozen=True)\n"
                "class CustomGeneric(Generic):\n"
                "    first: str\n"
                "    second: str\n\n"
                "def unpack(item: CustomGeneric):\n"
                "    return (item.first, item.second)\n",
                id="non-typing-generic-base",
            ),
        ],
    )
    def test_UnsafeClassDefinitionOrDecorator_IsSkipped(
        self, write_package: _WritePackage, source: str
    ) -> None:
        files = write_package({"models.py": source})

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_VerifiedTypingGenericBase_StillFlagsRecord(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n"
                    "from typing import Generic, TypeVar\n\n"
                    "T = TypeVar('T')\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Box(Generic[T]):\n"
                    "    left: str\n"
                    "    right: str\n\n"
                    "def unpack(box: Box[int]):\n"
                    "    return (box.left, box.right)\n"
                ),
            }
        )

        findings = list(check_record_unpacked_to_tuple(files))

        assert [(p.name, v.rule, v.line) for p, v in findings] == [
            ("models.py", RS_RECORD_UNPACKED_TO_TUPLE, 12)
        ]

    @pytest.mark.parametrize(
        "pep695_def",
        [
            pytest.param(
                "def f[Record](item: Record):\n    return (item.first, item.second)\n",
                id="function-type-param-shadows-record",
            ),
            pytest.param(
                "class Holder[Record]:\n    pass\n\n"
                "def unpack(item: Record):\n    return (item.first, item.second)\n",
                id="class-type-param-binds-record-name",
            ),
            pytest.param(
                "type Alias[Record] = list[Record]\n\n"
                "def unpack(item: Record):\n    return (item.first, item.second)\n",
                id="type-alias-param-binds-record-name",
            ),
        ],
    )
    def test_Pep695TypeParameters_CountAsBindings(
        self, write_package: _WritePackage, pep695_def: str
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Record:\n"
                    "    first: str\n"
                    "    second: str\n\n"
                    f"{pep695_def}"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param(
                "    if isinstance(item, SubRecord):\n"
                "        return (item.first, item.second)\n"
                "    return None\n",
                id="isinstance-narrows-receiver",
            ),
            pytest.param(
                "    if type(item) is SubRecord:\n"
                "        return (item.first, item.second)\n"
                "    return None\n",
                id="type-call-narrows-receiver",
            ),
            pytest.param(
                "    match item:\n"
                "        case SubRecord():\n"
                "            return (item.first, item.second)\n"
                "    return None\n",
                id="match-subject-narrows-receiver",
            ),
        ],
    )
    def test_TypeNarrowedReceiverInFunction_IsNotFlagged(
        self, write_package: _WritePackage, body: str
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Record:\n"
                    "    first: str\n"
                    "    second: str\n\n"
                    "@dataclass(frozen=True)\n"
                    "class SubRecord(Record):\n"
                    "    third: str\n\n"
                    "def unpack(item: Record):\n"
                    f"{body}"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    @pytest.mark.parametrize(
        ("body", "expected_line"),
        [
            pytest.param(
                "    assert isinstance(item.first, str)\n"
                "    return (item.first, item.second)\n",
                10,
                id="isinstance-on-attribute-does-not-silence",
            ),
            pytest.param(
                "    if type(item.first) is str:\n"
                "        return (item.first, item.second)\n"
                "    return None\n",
                10,
                id="type-on-attribute-does-not-silence",
            ),
            pytest.param(
                "    match item.first:\n"
                "        case 'a':\n"
                "            return (item.first, item.second)\n"
                "    return None\n",
                11,
                id="match-on-attribute-does-not-silence",
            ),
        ],
    )
    def test_TypeCheckOnReceiverAttribute_StillFlagsRecord(
        self, write_package: _WritePackage, body: str, expected_line: int
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Record:\n"
                    "    first: str\n"
                    "    second: str\n\n"
                    "def unpack(item: Record):\n"
                    f"{body}"
                ),
            }
        )

        findings = list(check_record_unpacked_to_tuple(files))

        assert [(p.name, v.rule, v.line) for p, v in findings] == [
            ("models.py", RS_RECORD_UNPACKED_TO_TUPLE, expected_line)
        ]

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param(
                "    a, b = item.first, item.second\n    return a + b\n",
                id="tuple-unpack-assignment",
            ),
            pytest.param(
                "    [a, b] = (item.first, item.second)\n    return a + b\n",
                id="list-unpack-assignment",
            ),
            pytest.param(
                "    return '-'.join((item.first, item.second))\n",
                id="join-call-argument",
            ),
            pytest.param(
                "    out = []\n"
                "    for part in (item.first, item.second):\n"
                "        out.append(part)\n"
                "    return out\n",
                id="for-loop-iterable",
            ),
            pytest.param(
                "    return [*(item.first, item.second)]\n",
                id="starred-tuple-unpack",
            ),
        ],
    )
    def test_TupleUsedAsIterable_IsNotFlagged(
        self, write_package: _WritePackage, body: str
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Record:\n"
                    "    first: str\n"
                    "    second: str\n\n"
                    "def use(item: Record):\n"
                    f"{body}"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param("    return (item.first, item.second)\n", id="return-value"),
            pytest.param(
                "    return other == (item.first, item.second)\n", id="comparison"
            ),
            pytest.param("    return {(item.first, item.second): 1}\n", id="dict-key"),
            pytest.param("    return {(item.first, item.second)}\n", id="set-member"),
            pytest.param(
                "    pair = (item.first, item.second)\n    return pair\n",
                id="single-name-assignment",
            ),
            pytest.param(
                "    return consume((item.first, item.second))\n",
                id="non-join-call-argument",
            ),
        ],
    )
    def test_TupleUsedAsValue_StillFlagsRecord(
        self, write_package: _WritePackage, body: str
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Record:\n"
                    "    first: str\n"
                    "    second: str\n\n"
                    "def use(item: Record, other):\n"
                    f"{body}"
                ),
            }
        )

        findings = list(check_record_unpacked_to_tuple(files))

        assert [(p.name, v.rule, v.line) for p, v in findings] == [
            ("models.py", RS_RECORD_UNPACKED_TO_TUPLE, 9)
        ]
