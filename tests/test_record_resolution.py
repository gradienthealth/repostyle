from collections.abc import Callable
from pathlib import Path

import pytest

from repostyle.rules import (
    RS_RECORD_UNPACKED_TO_TUPLE,
    check_record_unpacked_to_tuple,
)

_WritePackage = Callable[[dict[str, str]], list[tuple[Path, str]]]


class TestRecordResolutionAndInheritance:
    def test_BiggerRecordSharingFieldSubset_IsNotFlagged(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class OwnerScopeReview:\n"
                    "    scope: str\n"
                    "    capability: str\n\n"
                    "@dataclass(frozen=True)\n"
                    "class CatalogEntry:\n"
                    "    entry_id: str\n"
                    "    scope: str\n"
                    "    capability: str\n"
                    "    purpose: str\n"
                ),
                "catalog.py": (
                    "from collections.abc import Sequence\n"
                    "from pkg.models import CatalogEntry, OwnerScopeReview\n\n"
                    "def pairs(entries: Sequence[CatalogEntry]):\n"
                    "    return {(entry.scope, entry.capability) for entry in entries}\n"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_UnverifiedReceiver_IsNotFlagged(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Pair:\n"
                    "    first: str\n"
                    "    second: str\n"
                ),
                "lookup.py": (
                    "def key_of(pair):\n    return (pair.first, pair.second)\n"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_InheritedDataclass_RequiresFullInheritedFieldOrder(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Base:\n"
                    "    first: str\n"
                    "    second: str\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Child(Base):\n"
                    "    first: str\n"
                    "    third: str\n\n"
                    "def partial(child: Child):\n"
                    "    return (child.first, child.third)\n\n"
                    "def full(child: Child):\n"
                    "    return (child.first, child.second, child.third)\n"
                ),
            }
        )

        findings = list(check_record_unpacked_to_tuple(files))

        assert [(p.name, v.rule, v.line) for p, v in findings] == [
            ("models.py", RS_RECORD_UNPACKED_TO_TUPLE, 17)
        ]

    def test_DataclassWithUnresolvableBase_IsSkipped(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n"
                    "from external import ExternalBase\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Child(ExternalBase):\n"
                    "    left: str\n"
                    "    right: str\n\n"
                    "def unpack(child: Child):\n"
                    "    return (child.left, child.right)\n"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    @pytest.mark.parametrize(
        "override_line",
        [
            pytest.param("    third: ClassVar[int] = 1\n", id="classvar-override"),
            pytest.param("    third: InitVar[int] = 1\n", id="initvar-override"),
        ],
    )
    def test_SubclassClassVarOrInitVarOverride_RemovesInheritedField(
        self, write_package: _WritePackage, override_line: str
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import InitVar, dataclass\n"
                    "from typing import ClassVar\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Base:\n"
                    "    first: str\n"
                    "    second: str\n"
                    "    third: int = 0\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Sub(Base):\n"
                    f"{override_line}\n"
                    "def with_removed(sub: Sub):\n"
                    "    return (sub.first, sub.second, sub.third)\n\n"
                    "def remaining(sub: Sub):\n"
                    "    return (sub.first, sub.second)\n"
                ),
            }
        )

        findings = list(check_record_unpacked_to_tuple(files))

        assert [(p.name, v.rule, v.line) for p, v in findings] == [
            ("models.py", RS_RECORD_UNPACKED_TO_TUPLE, 18)
        ]

    def test_AmbiguousClassNameBoundInTwoScopes_IsNotFlagged(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "large.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Entry:\n"
                    "    first: str\n"
                    "    second: str\n"
                    "    third: str\n"
                ),
                "small.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Entry:\n"
                    "    first: str\n"
                    "    second: str\n"
                ),
                "use.py": (
                    "from pkg.large import Entry\n\n"
                    "def read_large(item: Entry):\n"
                    "    return (item.first, item.second)\n\n"
                    "def make_small():\n"
                    "    from pkg.small import Entry\n"
                    "    return Entry('a', 'b')\n"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param(
                "    class Inner:\n"
                "        pair = Triple('a', 'b', 'c')\n"
                "        key = (pair.first, pair.second)\n",
                id="nested-class-body-rebinds-name",
            ),
            pytest.param(
                "    for pair in triples:\n"
                "        pass\n"
                "    return (pair.first, pair.second)\n",
                id="after-for-loop-rebinds-name",
            ),
            pytest.param(
                "    pair = make_other()\n    return (pair.first, pair.second)\n",
                id="plain-reassignment",
            ),
            pytest.param(
                "    del pair\n    return (pair.first, pair.second)\n",
                id="deleted-receiver",
            ),
            pytest.param(
                "    with open_ctx() as pair:\n"
                "        return (pair.first, pair.second)\n",
                id="with-as-rebinds-name",
            ),
        ],
    )
    def test_StaleReceiverEvidenceAfterOtherBinding_IsNotFlagged(
        self, write_package: _WritePackage, body: str
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Pair:\n"
                    "    first: str\n"
                    "    second: str\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Triple:\n"
                    "    first: str\n"
                    "    second: str\n"
                    "    third: str\n"
                ),
                "use.py": (
                    "from pkg.models import Pair, Triple\n\n"
                    "def check(pair: Pair, triples):\n"
                    f"{body}"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_DeepUnionInsideTupleAnnotation_DoesNotHitRecursionLimit(
        self, write_package: _WritePackage
    ) -> None:
        deep_union = " | ".join(["int"] * 1200)
        files = write_package(
            {
                "deep.py": (
                    f"def accept(x: tuple[{deep_union}, str]) -> None:\n    pass\n"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []
