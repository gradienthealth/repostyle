from collections.abc import Callable
from pathlib import Path

import pytest

from repostyle.explain import explain_rule
from repostyle.rules import (
    RS_MUTABLE_CONTAINER_EXPOSURE,
    Severity,
    check_mutable_container_exposure,
    severity_of,
)
from repostyle.runner import lint_package, resolve_enabled_rules

_WritePackage = Callable[[dict[str, str]], list[tuple[Path, str]]]


class TestCheckMutableContainerExposurePositives:
    @pytest.mark.parametrize(
        ("source", "container", "suggestion"),
        [
            pytest.param(
                "def items() -> list[int]:\n    return []\n",
                "'list'",
                "'tuple' or 'Sequence'",
                id="builtin-list-generic",
            ),
            pytest.param(
                "def items() -> list:\n    return []\n",
                "'list'",
                "'tuple' or 'Sequence'",
                id="builtin-list-bare",
            ),
            pytest.param(
                "def index() -> dict[str, int]:\n    return {}\n",
                "'dict'",
                "'Mapping'",
                id="builtin-dict-generic",
            ),
            pytest.param(
                "def index() -> dict:\n    return {}\n",
                "'dict'",
                "'Mapping'",
                id="builtin-dict-bare",
            ),
            pytest.param(
                "def tags() -> set[str]:\n    return set()\n",
                "'set'",
                "'frozenset' or 'AbstractSet'",
                id="builtin-set-generic",
            ),
            pytest.param(
                "def tags() -> set:\n    return set()\n",
                "'set'",
                "'frozenset' or 'AbstractSet'",
                id="builtin-set-bare",
            ),
            pytest.param(
                "def raw() -> bytearray:\n    return bytearray()\n",
                "'bytearray'",
                "'bytes'",
                id="builtin-bytearray",
            ),
            pytest.param(
                "import builtins\ndef items() -> builtins.list[int]:\n    return []\n",
                "'list'",
                "'tuple' or 'Sequence'",
                id="qualified-builtins-list",
            ),
            pytest.param(
                "from collections import deque\n"
                + "def queue() -> deque[int]:\n    return deque()\n",
                "'deque'",
                "'tuple' or 'Sequence'",
                id="collections-deque",
            ),
            pytest.param(
                "from collections import defaultdict\n"
                + "def groups() -> defaultdict[str, int]:\n"
                + "    return defaultdict(int)\n",
                "'defaultdict'",
                "'Mapping'",
                id="collections-defaultdict",
            ),
            pytest.param(
                "from collections import OrderedDict\n"
                + "def ordered() -> OrderedDict[str, int]:\n"
                + "    return OrderedDict()\n",
                "'OrderedDict'",
                "'Mapping'",
                id="collections-ordered-dict",
            ),
            pytest.param(
                "from collections import Counter\n"
                + "def counts() -> Counter[str]:\n    return Counter()\n",
                "'Counter'",
                "'Mapping'",
                id="collections-counter",
            ),
            pytest.param(
                "import collections\n"
                + "def queue() -> collections.deque[int]:\n"
                + "    return collections.deque()\n",
                "'deque'",
                "'tuple' or 'Sequence'",
                id="qualified-collections-deque",
            ),
            pytest.param(
                "from collections.abc import MutableMapping\n"
                + "def cfg() -> MutableMapping[str, int]:\n    return {}\n",
                "'MutableMapping'",
                "'Mapping'",
                id="collections-abc-mutable-mapping",
            ),
            pytest.param(
                "from collections.abc import MutableSequence\n"
                + "def items() -> MutableSequence[int]:\n    return []\n",
                "'MutableSequence'",
                "'tuple' or 'Sequence'",
                id="collections-abc-mutable-sequence",
            ),
            pytest.param(
                "from collections.abc import MutableSet\n"
                + "def tags() -> MutableSet[str]:\n    return set()\n",
                "'MutableSet'",
                "'frozenset' or 'AbstractSet'",
                id="collections-abc-mutable-set",
            ),
            pytest.param(
                "import collections.abc\n"
                + "def cfg() -> collections.abc.MutableMapping[str, int]:\n"
                + "    return {}\n",
                "'MutableMapping'",
                "'Mapping'",
                id="dotted-collections-abc",
            ),
            pytest.param(
                "import collections.abc as cabc\n"
                + "def items() -> cabc.MutableSequence[int]:\n    return []\n",
                "'MutableSequence'",
                "'tuple' or 'Sequence'",
                id="aliased-collections-abc",
            ),
            pytest.param(
                "from collections import abc as cabc\n"
                + "def tags() -> cabc.MutableSet[str]:\n    return set()\n",
                "'MutableSet'",
                "'frozenset' or 'AbstractSet'",
                id="from-collections-import-abc-alias",
            ),
            pytest.param(
                "from typing import List\ndef items() -> List[int]:\n    return []\n",
                "'List'",
                "'tuple' or 'Sequence'",
                id="typing-list",
            ),
            pytest.param(
                "from typing import Dict\n"
                + "def cfg() -> Dict[str, int]:\n    return {}\n",
                "'Dict'",
                "'Mapping'",
                id="typing-dict",
            ),
            pytest.param(
                "from typing import Set\ndef tags() -> Set[str]:\n    return set()\n",
                "'Set'",
                "'frozenset' or 'AbstractSet'",
                id="typing-set",
            ),
            pytest.param(
                "from typing import DefaultDict\n"
                + "def groups() -> DefaultDict[str, int]:\n    return {}\n",
                "'DefaultDict'",
                "'Mapping'",
                id="typing-defaultdict",
            ),
            pytest.param(
                "from typing import OrderedDict\n"
                + "def ordered() -> OrderedDict[str, int]:\n    return {}\n",
                "'OrderedDict'",
                "'Mapping'",
                id="typing-ordered-dict",
            ),
            pytest.param(
                "from typing import Counter\n"
                + "def counts() -> Counter[str]:\n    return {}\n",
                "'Counter'",
                "'Mapping'",
                id="typing-counter",
            ),
            pytest.param(
                "from typing import Deque\ndef queue() -> Deque[int]:\n    return []\n",
                "'Deque'",
                "'tuple' or 'Sequence'",
                id="typing-deque",
            ),
            pytest.param(
                "from typing import MutableMapping\n"
                + "def cfg() -> MutableMapping[str, int]:\n    return {}\n",
                "'MutableMapping'",
                "'Mapping'",
                id="typing-mutable-mapping",
            ),
            pytest.param(
                "from typing import MutableSequence\n"
                + "def items() -> MutableSequence[int]:\n    return []\n",
                "'MutableSequence'",
                "'tuple' or 'Sequence'",
                id="typing-mutable-sequence",
            ),
            pytest.param(
                "from typing import MutableSet\n"
                + "def tags() -> MutableSet[str]:\n    return set()\n",
                "'MutableSet'",
                "'frozenset' or 'AbstractSet'",
                id="typing-mutable-set",
            ),
            pytest.param(
                "import typing as t\ndef cfg() -> t.Dict[str, int]:\n    return {}\n",
                "'Dict'",
                "'Mapping'",
                id="aliased-typing-module",
            ),
            pytest.param(
                "from typing import List as IntList\n"
                + "def items() -> IntList[int]:\n    return []\n",
                "'List'",
                "'tuple' or 'Sequence'",
                id="aliased-typing-symbol",
            ),
            pytest.param(
                "from collections import deque as Queue\n"
                + "def queue() -> Queue[int]:\n    return Queue()\n",
                "'deque'",
                "'tuple' or 'Sequence'",
                id="aliased-collections-symbol",
            ),
            pytest.param(
                "from typing_extensions import Deque\n"
                + "def queue() -> Deque[int]:\n    return []\n",
                "'Deque'",
                "'tuple' or 'Sequence'",
                id="typing-extensions-deque",
            ),
            pytest.param(
                "async def fetch() -> list[str]:\n    return []\n",
                "'list'",
                "'tuple' or 'Sequence'",
                id="async-public-function",
            ),
        ],
    )
    def test_PublicFunctionMutableReturn_IsFlagged(
        self,
        write_package: _WritePackage,
        source: str,
        container: str,
        suggestion: str,
    ) -> None:
        files = write_package({"api.py": source})

        findings = list(check_mutable_container_exposure(files))

        assert len(findings) == 1
        path, violation = findings[0]
        assert path.name == "api.py"
        assert violation.rule == RS_MUTABLE_CONTAINER_EXPOSURE
        assert container in violation.message
        assert suggestion in violation.message

    @pytest.mark.parametrize(
        ("source", "container"),
        [
            pytest.param(
                "def items() -> list[int] | None:\n    return None\n",
                "'list'",
                id="pipe-union-left",
            ),
            pytest.param(
                "def items() -> None | dict[str, int]:\n    return None\n",
                "'dict'",
                id="pipe-union-right",
            ),
            pytest.param(
                "def items() -> str | int | set[str]:\n    return ''\n",
                "'set'",
                id="pipe-union-three-members",
            ),
            pytest.param(
                "from typing import Optional\n"
                + "def items() -> Optional[list[int]]:\n    return None\n",
                "'list'",
                id="typing-optional",
            ),
            pytest.param(
                "from typing import Union\n"
                + "def items() -> Union[str, dict[str, int], None]:\n    return None\n",
                "'dict'",
                id="typing-union",
            ),
            pytest.param(
                "import typing as t\n"
                + "def items() -> t.Optional[set[str]]:\n    return None\n",
                "'set'",
                id="aliased-typing-optional",
            ),
            pytest.param(
                "from typing import Annotated\n"
                + "def items() -> Annotated[list[int], 'meta']:\n    return []\n",
                "'list'",
                id="typing-annotated",
            ),
            pytest.param(
                'def items() -> "list[int]":\n    return []\n',
                "'list'",
                id="string-annotation",
            ),
            pytest.param(
                "from typing import Optional\n"
                + 'def items() -> "Optional[dict[str, int]]":\n    return None\n',
                "'dict'",
                id="string-optional-annotation",
            ),
        ],
    )
    def test_TopLevelUnionAndStringReturn_IsFlagged(
        self, write_package: _WritePackage, source: str, container: str
    ) -> None:
        files = write_package({"api.py": source})

        findings = list(check_mutable_container_exposure(files))

        assert len(findings) == 1
        assert findings[0][1].rule == RS_MUTABLE_CONTAINER_EXPOSURE
        assert container in findings[0][1].message

    def test_PublicMethodsPropertiesOverloadsAndRepoBases_AreFlagged(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "base.py": "class Base:\n    pass\n",
                "service.py": (
                    "from typing import Generic, TypeVar, overload\n"
                    + "from pkg.base import Base\n\n"
                    + "T = TypeVar('T')\n\n"
                    + "class Service(Base, Generic[T]):\n"
                    + "    @property\n"
                    + "    def tags(self) -> set[str]:\n"
                    + "        return set()\n\n"
                    + "    async def fetch(self) -> list[str]:\n"
                    + "        return []\n\n"
                    + "    @classmethod\n"
                    + "    def defaults(cls) -> dict[str, int]:\n"
                    + "        return {}\n\n"
                    + "@overload\n"
                    + "def parse(raw: int) -> list[int]: ...\n"
                    + "@overload\n"
                    + "def parse(raw: str) -> list[str]: ...\n"
                    + "def parse(raw: int | str) -> list[int] | list[str]:\n"
                    + "    return []\n"
                ),
            }
        )

        findings = list(check_mutable_container_exposure(files))

        assert [(p.name, v.rule, v.line) for p, v in findings] == [
            ("service.py", RS_MUTABLE_CONTAINER_EXPOSURE, 8),
            ("service.py", RS_MUTABLE_CONTAINER_EXPOSURE, 11),
            ("service.py", RS_MUTABLE_CONTAINER_EXPOSURE, 15),
            ("service.py", RS_MUTABLE_CONTAINER_EXPOSURE, 19),
            ("service.py", RS_MUTABLE_CONTAINER_EXPOSURE, 21),
            ("service.py", RS_MUTABLE_CONTAINER_EXPOSURE, 22),
        ]
        assert "'Service.tags'" in findings[0][1].message
        assert "'Service.fetch'" in findings[1][1].message
        assert "'Service.defaults'" in findings[2][1].message

    @pytest.mark.parametrize(
        ("source", "expected_field", "expected_container"),
        [
            pytest.param(
                "from dataclasses import dataclass\n\n"
                + "@dataclass(frozen=True)\n"
                + "class Policy:\n"
                + "    hosts: list[str]\n",
                "'Policy.hosts'",
                "'list'",
                id="from-dataclasses-frozen",
            ),
            pytest.param(
                "import dataclasses\n\n"
                + "@dataclasses.dataclass(frozen=True, slots=True)\n"
                + "class Policy:\n"
                + "    headers: dict[str, str]\n",
                "'Policy.headers'",
                "'dict'",
                id="module-dataclasses-frozen",
            ),
            pytest.param(
                "import dataclasses as dc\n\n"
                + "@dc.dataclass(frozen=True)\n"
                + "class Policy:\n"
                + "    flags: set[str] | None = None\n",
                "'Policy.flags'",
                "'set'",
                id="aliased-module-dataclasses-frozen",
            ),
            pytest.param(
                "from dataclasses import dataclass as frozen_dc\n\n"
                + "@frozen_dc(frozen=True)\n"
                + "class Policy:\n"
                + "    raw: bytearray\n",
                "'Policy.raw'",
                "'bytearray'",
                id="aliased-symbol-dataclasses-frozen",
            ),
            pytest.param(
                "from collections import Counter\n"
                + "from dataclasses import dataclass\n\n"
                + "@dataclass(frozen=True)\n"
                + "class _PrivateRecord:\n"
                + "    counts: Counter[str]\n",
                "'_PrivateRecord.counts'",
                "'Counter'",
                id="private-frozen-dataclass-field",
            ),
            pytest.param(
                "from dataclasses import dataclass\n\n"
                + "@dataclass(frozen=True)\n"
                + "class Policy:\n"
                + '    hosts: "list[str]"\n',
                "'Policy.hosts'",
                "'list'",
                id="string-annotated-frozen-field",
            ),
        ],
    )
    def test_FrozenDataclassMutableField_IsFlagged(
        self,
        write_package: _WritePackage,
        source: str,
        expected_field: str,
        expected_container: str,
    ) -> None:
        files = write_package({"models.py": source})

        findings = list(check_mutable_container_exposure(files))

        assert len(findings) == 1
        _, violation = findings[0]
        assert violation.rule == RS_MUTABLE_CONTAINER_EXPOSURE
        assert expected_field in violation.message
        assert expected_container in violation.message


class TestMutableContainerIntegration:
    def test_RuleMetadataAndDefaultRegistration_MatchContract(self) -> None:
        assert RS_MUTABLE_CONTAINER_EXPOSURE in resolve_enabled_rules(None)
        assert severity_of(RS_MUTABLE_CONTAINER_EXPOSURE) is Severity.WARNING
        card = explain_rule(RS_MUTABLE_CONTAINER_EXPOSURE)
        assert card is not None
        assert "mutable-container-exposure" in card
        assert "(warning)" in card

    def test_InlineSuppression_SilencesFindingInRunner(
        self, write_package: _WritePackage
    ) -> None:
        files = write_package(
            {
                "api.py": (
                    "def items() -> list[str]:  # style: ignore[RS080]\n    return []\n"
                ),
            }
        )
        target = files[0][0]

        assert lint_package([target], {RS_MUTABLE_CONTAINER_EXPOSURE}) == {}
