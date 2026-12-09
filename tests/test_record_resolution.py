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
                    + "@dataclass(frozen=True)\n"
                    + "class OwnerScopeReview:\n"
                    + "    scope: str\n"
                    + "    capability: str\n\n"
                    + "@dataclass(frozen=True)\n"
                    + "class CatalogEntry:\n"
                    + "    entry_id: str\n"
                    + "    scope: str\n"
                    + "    capability: str\n"
                    + "    purpose: str\n"
                ),
                "catalog.py": (
                    "from collections.abc import Sequence\n"
                    + "from pkg.models import CatalogEntry, OwnerScopeReview\n\n"
                    + "def pairs(entries: Sequence[CatalogEntry]):\n"
                    + "    return {(entry.scope, entry.capability) for entry in entries}\n"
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
                    + "@dataclass(frozen=True)\n"
                    + "class Pair:\n"
                    + "    first: str\n"
                    + "    second: str\n"
                ),
                "lookup.py": (
                    "def key_of(pair):\n    return (pair.first, pair.second)\n"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_InheritedDataclassWithoutOverrides_RequiresFullFieldOrder(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    + "@dataclass(frozen=True)\n"
                    + "class Base:\n"
                    + "    first: str\n"
                    + "    second: str\n\n"
                    + "@dataclass(frozen=True)\n"
                    + "class Child(Base):\n"
                    + "    third: str\n\n"
                    + "def partial(child: Child):\n"
                    + "    return (child.first, child.third)\n\n"
                    + "def full(child: Child):\n"
                    + "    return (child.first, child.second, child.third)\n"
                ),
            }
        )

        findings = list(check_record_unpacked_to_tuple(files))

        assert [(p.name, v.rule, v.line) for p, v in findings] == [
            ("models.py", RS_RECORD_UNPACKED_TO_TUPLE, 16)
        ]

    @pytest.mark.parametrize(
        "models_source",
        [
            pytest.param(
                "from dataclasses import dataclass\n\n"
                + "@dataclass(frozen=True)\n"
                + "class Base:\n"
                + "    first: str\n"
                + "    second: str\n\n"
                + "@dataclass(frozen=True)\n"
                + "class Child(Base):\n"
                + "    first: str\n"
                + "    third: str\n\n"
                + "def full(child: Child):\n"
                + "    return (child.first, child.second, child.third)\n",
                id="overridden-field-in-subclass",
            ),
            pytest.param(
                "from dataclasses import dataclass\n"
                + "from typing import ClassVar\n\n"
                + "@dataclass(frozen=True)\n"
                + "class Base:\n"
                + "    a: int\n"
                + "    b: int\n"
                + "    c: int\n\n"
                + "@dataclass(frozen=True)\n"
                + "class Child(Base):\n"
                + "    a: ClassVar[int] = 1\n\n"
                + "@dataclass(frozen=True)\n"
                + "class Grand(Child):\n"
                + "    a: int\n\n"
                + "def read(grand: Grand):\n"
                + "    return (grand.a, grand.b, grand.c), (grand.b, grand.c, grand.a)\n",
                id="grandchild-redeclaring-classvar-overridden-field",
            ),
            pytest.param(
                "from dataclasses import InitVar, dataclass\n"
                + "from typing import ClassVar\n\n"
                + "@dataclass(frozen=True)\n"
                + "class WithClassVar:\n"
                + "    version: ClassVar[int] = 1\n"
                + "    first: str\n"
                + "    second: str\n\n"
                + "@dataclass(frozen=True)\n"
                + "class WithInitVar:\n"
                + "    raw: InitVar[str] = ''\n"
                + "    first: str\n"
                + "    second: str\n\n"
                + "def read(a: WithClassVar, b: WithInitVar):\n"
                + "    return (a.first, a.second), (b.first, b.second)\n",
                id="direct-classvar-or-initvar-fields",
            ),
            pytest.param(
                "from dataclasses import dataclass\n\n"
                + "@dataclass(frozen=True)\n"
                + "class StringAnnotated:\n"
                + "    first: 'str'\n"
                + "    second: str\n\n"
                + "def read(item: StringAnnotated):\n"
                + "    return (item.first, item.second)\n",
                id="string-field-annotation",
            ),
            pytest.param(
                "from dataclasses import dataclass\n"
                + "from typing import ClassVar as CV\n\n"
                + "@dataclass(frozen=True)\n"
                + "class Base:\n"
                + "    a: int\n"
                + "    b: int\n"
                + "    c: int = 0\n\n"
                + "@dataclass(frozen=True)\n"
                + "class Child(Base):\n"
                + "    c: CV[int] = 0\n\n"
                + "def read(child: Child):\n"
                + "    return (child.a, child.b), (child.a, child.b, child.c)\n",
                id="aliased-typing-classvar-import",
            ),
            pytest.param(
                "import dataclasses as dc\n\n"
                + "@dc.dataclass(frozen=True)\n"
                + "class Pair:\n"
                + "    first: str\n"
                + "    second: str\n\n"
                + "def read(pair: Pair):\n"
                + "    return (pair.first, pair.second)\n",
                id="aliased-dataclasses-import",
            ),
        ],
    )
    def test_UnsafeClassHierarchyOrAliasedTypingImport_IsSkipped(
        self, write_package: _WritePackage, models_source: str
    ) -> None:
        files = write_package({"models.py": models_source})

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_DataclassWithUnresolvableBase_IsSkipped(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n"
                    + "from external import ExternalBase\n\n"
                    + "@dataclass(frozen=True)\n"
                    + "class Child(ExternalBase):\n"
                    + "    left: str\n"
                    + "    right: str\n\n"
                    + "def unpack(child: Child):\n"
                    + "    return (child.left, child.right)\n"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_AmbiguousClassNameBoundInTwoScopes_IsNotFlagged(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "large.py": (
                    "from dataclasses import dataclass\n\n"
                    + "@dataclass(frozen=True)\n"
                    + "class Entry:\n"
                    + "    first: str\n"
                    + "    second: str\n"
                    + "    third: str\n"
                ),
                "small.py": (
                    "from dataclasses import dataclass\n\n"
                    + "@dataclass(frozen=True)\n"
                    + "class Entry:\n"
                    + "    first: str\n"
                    + "    second: str\n"
                ),
                "use.py": (
                    "from pkg.large import Entry\n\n"
                    + "def read_large(item: Entry):\n"
                    + "    return (item.first, item.second)\n\n"
                    + "def make_small():\n"
                    + "    from pkg.small import Entry\n"
                    + "    return Entry('a', 'b')\n"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_ClassNameShadowedByFunctionParameter_IsNotFlagged(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    + "@dataclass(frozen=True)\n"
                    + "class Pair:\n"
                    + "    first: str\n"
                    + "    second: str\n\n"
                    + "def make(Pair):\n"
                    + "    x = Pair()\n"
                    + "    return (x.first, x.second)\n"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    @pytest.mark.parametrize(
        "use_source",
        [
            pytest.param(
                "from pkg.models import Pair, Triple\n\n"
                + "x = Triple('a', 'b', 'c')\n\n"
                + "class Holder:\n"
                + "    x = Pair('a', 'b')\n"
                + "    def method(self):\n"
                + "        return (x.first, x.second)\n",
                id="module-triple-and-class-local-pair-method",
            ),
            pytest.param(
                "from pkg.models import Pair\n\n"
                + "x = Pair('a', 'b')\n"
                + "y = (x.first, x.second)\n",
                id="module-level-tuple",
            ),
            pytest.param(
                "from pkg.models import Pair\n\n"
                + "def outer(x: Pair):\n"
                + "    class Local:\n"
                + "        key = (x.first, x.second)\n"
                + "    return Local\n",
                id="nested-class-body-does-not-inherit-evidence",
            ),
            pytest.param(
                "from pkg.models import Pair\n\n"
                + "def outer(x: Pair):\n"
                + "    return lambda: (x.first, x.second)\n",
                id="lambda-does-not-inherit-evidence",
            ),
            pytest.param(
                "from pkg.models import Pair\n\n"
                + "def outer(x: Pair):\n"
                + "    return [(x.first, x.second) for _ in range(1)]\n",
                id="comprehension-does-not-inherit-evidence",
            ),
            pytest.param(
                "from pkg.models import Pair\n\n"
                + "def outer(x: Pair):\n"
                + "    def inner():\n"
                + "        return (x.first, x.second)\n"
                + "    return inner\n",
                id="nested-function-does-not-inherit-evidence",
            ),
        ],
    )
    def test_NonFunctionAndNestedScopes_DoNotInheritEvidence(
        self, write_package: _WritePackage, use_source: str
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    + "@dataclass(frozen=True)\n"
                    + "class Pair:\n"
                    + "    first: str\n"
                    + "    second: str\n\n"
                    + "@dataclass(frozen=True)\n"
                    + "class Triple:\n"
                    + "    first: str\n"
                    + "    second: str\n"
                    + "    third: str\n"
                ),
                "use.py": use_source,
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param(
                "    class Inner:\n"
                + "        pair = Triple('a', 'b', 'c')\n"
                + "        key = (pair.first, pair.second)\n",
                id="nested-class-body-rebinds-name",
            ),
            pytest.param(
                "    for pair in triples:\n"
                + "        pass\n"
                + "    return (pair.first, pair.second)\n",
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
                + "        return (pair.first, pair.second)\n",
                id="with-as-rebinds-name",
            ),
            pytest.param(
                "    def inner(arg=(pair := Triple('a', 'b', 'c'))):\n"
                + "        return arg\n"
                + "    return (pair.first, pair.second)\n",
                id="nested-def-default-walrus-rebinds-name",
            ),
            pytest.param(
                "    fn = lambda: (pair := Triple('a', 'b', 'c'))\n"
                + "    fn()\n"
                + "    return (pair.first, pair.second)\n",
                id="lambda-walrus-rebinds-name",
            ),
            pytest.param(
                "    def inner():\n"
                + "        global pair\n"
                + "        return (pair.first, pair.second)\n"
                + "    return (pair.first, pair.second)\n",
                id="nested-global-disqualifies-evidence",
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
                    + "@dataclass(frozen=True)\n"
                    + "class Pair:\n"
                    + "    first: str\n"
                    + "    second: str\n\n"
                    + "@dataclass(frozen=True)\n"
                    + "class Triple:\n"
                    + "    first: str\n"
                    + "    second: str\n"
                    + "    third: str\n"
                ),
                "use.py": (
                    "from pkg.models import Pair, Triple\n\n"
                    + "def check(pair: Pair, triples):\n"
                    + f"{body}"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_ComprehensionRebindingParamName_ConservativelyUnflagged(
        self, write_package: _WritePackage
    ) -> None:
        # Conservative single-binding choice: any second binding of `pair` in
        # the function subtree (even a comprehension target) drops evidence.
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    + "@dataclass(frozen=True)\n"
                    + "class Pair:\n"
                    + "    first: str\n"
                    + "    second: str\n\n"
                    + "def unpack(pair: Pair):\n"
                    + "    tmp = [pair for pair in range(3)]\n"
                    + "    return tmp, (pair.first, pair.second)\n"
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

    def test_SurrogateStringAnnotations_DoNotCrash(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "models.py": (
                    "from dataclasses import dataclass\n"
                    + "from typing import Literal\n\n"
                    + "@dataclass(frozen=True)\n"
                    + "class SurrogateField:\n"
                    + '    tag: Literal["\\ud800"]\n'
                    + "    code: str\n\n"
                    + 'def accept(x: "\\ud800") -> None:\n'
                    + "    pass\n"
                ),
            }
        )

        assert list(check_record_unpacked_to_tuple(files)) == []
