import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from repostyle.rules import check_mutable_container_exposure

_WritePackage = Callable[[dict[str, str]], list[tuple[Path, str]]]
_REQUIRES_PEP695 = pytest.mark.skipif(
    sys.version_info < (3, 12), reason="PEP 695 syntax requires Python 3.12+"
)


class TestMutableContainerNegatives:
    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "def _helper() -> list[int]:\n    return []\n",
                id="private-module-function",
            ),
            pytest.param(
                "def __getattr__(name: str) -> list[int]:\n    return []\n",
                id="dunder-module-function",
            ),
            pytest.param(
                "def outer() -> int:\n"
                + "    def inner() -> list[int]:\n"
                + "        return []\n"
                + "    return len(inner())\n",
                id="nested-function",
            ),
            pytest.param(
                "class _Private:\n    def items(self) -> list[int]:\n        return []\n",
                id="method-of-private-class",
            ),
            pytest.param(
                "class Public:\n"
                + "    def _items(self) -> list[int]:\n        return []\n"
                + "    def __copy__(self) -> list[int]:\n        return []\n"
                + "    def run(self) -> int:\n"
                + "        def inner() -> dict[str, int]:\n            return {}\n"
                + "        return len(inner())\n",
                id="private-dunder-and-nested-inside-public-class",
            ),
            pytest.param(
                "class Outer:\n"
                + "    class Inner:\n"
                + "        def items(self) -> list[int]:\n"
                + "            return []\n",
                id="nested-class-method",
            ),
        ],
    )
    def test_PrivateDunderAndNestedDefinitions_AreNotFlagged(
        self, write_package: _WritePackage, source: str
    ) -> None:
        files = write_package({"api.py": source})

        assert list(check_mutable_container_exposure(files)) == []

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "from typing import override\n\n"
                + "class Sub:\n"
                + "    @override\n"
                + "    def items(self) -> list[int]:\n"
                + "        return []\n",
                id="bare-override",
            ),
            pytest.param(
                "import typing\n\n"
                + "class Sub:\n"
                + "    @typing.override\n"
                + "    def items(self) -> list[int]:\n"
                + "        return []\n",
                id="typing-override",
            ),
            pytest.param(
                "import typing_extensions\n\n"
                + "class Sub:\n"
                + "    @typing_extensions.override\n"
                + "    def items(self) -> list[int]:\n"
                + "        return []\n",
                id="typing-extensions-override",
            ),
            pytest.param(
                "from typing import override as ov\n\n"
                + "class Sub:\n"
                + "    @ov\n"
                + "    def items(self) -> list[int]:\n"
                + "        return []\n",
                id="aliased-override",
            ),
            pytest.param(
                "try:\n"
                + "    from typing import override\n"
                + "except ImportError:\n"
                + "    from typing_extensions import override\n\n"
                + "class Sub:\n"
                + "    @override\n"
                + "    def items(self) -> list[int]:\n"
                + "        return []\n",
                id="try-except-fallback-override",
            ),
        ],
    )
    def test_OverrideDecoratedMethods_AreNotFlagged(
        self, write_package: _WritePackage, source: str
    ) -> None:
        files = write_package({"sub.py": source})

        assert list(check_mutable_container_exposure(files)) == []

    @pytest.mark.parametrize(
        "modules",
        [
            pytest.param(
                {
                    "fmt.py": (
                        "import logging\n\n"
                        + "class CustomFormatter(logging.Formatter):\n"
                        + "    def format_parts(self) -> list[str]:\n"
                        + "        return []\n"
                    )
                },
                id="logging-formatter-subclass",
            ),
            pytest.param(
                {
                    "enc.py": (
                        "import json\n\n"
                        + "class CustomEncoder(json.JSONEncoder):\n"
                        + "    def default(self, obj: object) -> dict[str, object]:\n"
                        + "        return {}\n"
                    )
                },
                id="json-encoder-subclass",
            ),
            pytest.param(
                {
                    "vis.py": (
                        "import ast\n\n"
                        + "class Collector(ast.NodeVisitor):\n"
                        + "    def visit_Name(self, node: ast.Name) -> list[str]:\n"
                        + "        return []\n"
                    )
                },
                id="ast-node-visitor-subclass",
            ),
            pytest.param(
                {
                    "mapping.py": (
                        "class CustomDict(dict[str, int]):\n"
                        + "    def copy(self) -> dict[str, int]:\n"
                        + "        return {}\n"
                    )
                },
                id="builtin-dict-subclass",
            ),
            pytest.param(
                {
                    "base.py": (
                        "import json\n\nclass BaseEncoder(json.JSONEncoder):\n    pass\n"
                    ),
                    "child.py": (
                        "from pkg.base import BaseEncoder\n\n"
                        + "class ChildEncoder(BaseEncoder):\n"
                        + "    def default(self, obj: object) -> dict[str, object]:\n"
                        + "        return {}\n"
                    ),
                },
                id="transitive-library-base-subclass",
            ),
            pytest.param(
                {
                    "shadow.py": (
                        "object = type('Fake', (), {})\n\n"
                        + "class Sub(object):\n"
                        + "    def items(self) -> list[int]:\n"
                        + "        return []\n"
                    )
                },
                id="shadowed-object-base",
            ),
            pytest.param(
                {
                    "status.py": (
                        "from enum import Enum\n\n"
                        + "class Status:\n"
                        + "    pass\n\n"
                        + "LegacyStatus = Status\n\n"
                        + "class Status(Enum):\n"
                        + "    def labels(self) -> list[str]:\n"
                        + "        return []\n"
                    )
                },
                id="redefined-class-with-library-base",
            ),
            pytest.param(
                {
                    "rebound.py": (
                        "class Base:\n"
                        + "    pass\n\n"
                        + "Base = type('Wrapped', (), {})\n\n"
                        + "class Sub(Base):\n"
                        + "    def items(self) -> list[int]:\n"
                        + "        return []\n"
                    )
                },
                id="rebound-base-class-skipped",
            ),
        ],
    )
    def test_LibraryBaseSubclasses_AreNotFlagged(
        self, write_package: _WritePackage, modules: dict[str, str]
    ) -> None:
        files = write_package(modules)

        assert list(check_mutable_container_exposure(files)) == []

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "list = tuple\ndef items() -> list[int]:\n    return ()\n",
                id="module-rebound-list",
            ),
            pytest.param(
                "def items(list: type) -> list[int]:\n    return list()\n",
                id="parameter-rebound-list",
            ),
            pytest.param(
                "def items() -> dict[str, int]:\n    dict = {}\n    return dict\n",
                id="own-body-rebound-dict",
            ),
            pytest.param(
                "class Store:\n"
                + "    def set(self) -> None:\n"
                + "        pass\n\n"
                + "    def tags(self) -> set[str]:\n"
                + "        return set()\n",
                id="enclosing-class-body-rebound-set",
            ),
            pytest.param(
                "from dataclasses import dataclass\n\n"
                + "def outer(list: type) -> None:\n"
                + "    @dataclass(frozen=True)\n"
                + "    class Inner:\n"
                + "        items: list[int]\n",
                id="enclosing-function-rebound-list-for-nested-frozen",
            ),
            pytest.param(
                "class set:\n    pass\n\ndef tags() -> set:\n    return set()\n",
                id="class-rebound-set",
            ),
            pytest.param(
                "from custom import bytearray\n"
                + "def raw() -> bytearray:\n    return bytearray()\n",
                id="import-rebound-bytearray",
            ),
            pytest.param(
                "def items[list]() -> list:\n    raise NotImplementedError\n",
                marks=_REQUIRES_PEP695,
                id="type-param-rebound-list",
            ),
            pytest.param(
                "type list = tuple[int, ...]\ndef items() -> list:\n    return ()\n",
                marks=_REQUIRES_PEP695,
                id="type-alias-rebound-list",
            ),
        ],
    )
    def test_ShadowedBuiltins_AreNotFlagged(
        self, write_package: _WritePackage, source: str
    ) -> None:
        files = write_package({"api.py": source})

        assert list(check_mutable_container_exposure(files)) == []

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "def items() -> List[int]:\n    return []\n",
                id="unimported-typing-list",
            ),
            pytest.param(
                "from thirdparty import List, MutableMapping, deque\n"
                + "def a() -> List[int]:\n    return []\n"
                + "def b() -> MutableMapping[str, int]:\n    return {}\n"
                + "def c() -> deque[int]:\n    return []\n",
                id="thirdparty-mutable-names",
            ),
            pytest.param(
                "from .typing import List\ndef items() -> List[int]:\n    return []\n",
                id="relative-typing-import",
            ),
            pytest.param(
                "from typing import Sequence as List, Mapping as Dict, FrozenSet as Set\n"
                + "def a() -> List[int]:\n    return ()\n"
                + "def b() -> Dict[str, int]:\n    return {}\n"
                + "def c() -> Set[str]:\n    return frozenset()\n",
                id="immutable-aliased-to-mutable-name",
            ),
            pytest.param(
                "import thirdparty as typing\n"
                + "def items() -> typing.List[int]:\n    return []\n",
                id="thirdparty-aliased-as-typing",
            ),
            pytest.param(
                "from typing import List\n"
                + "List = tuple\n"
                + "def items() -> List[int]:\n    return ()\n",
                id="rebound-typing-import",
            ),
            pytest.param(
                "class Optional:\n    pass\n\n"
                + "def items() -> Optional[list[int]]:\n    return Optional()\n",
                id="unverified-optional-wrapper",
            ),
            pytest.param(
                "from other import *\n"
                + "from dataclasses import dataclass\n\n"
                + "def items() -> list[int]:\n    return []\n\n"
                + "@dataclass(frozen=True)\n"
                + "class Box:\n"
                + "    values: list[int]\n",
                id="star-import-disables-file",
            ),
            pytest.param(
                "from thirdparty import dataclass\n\n"
                + "@dataclass(frozen=True)\n"
                + "class Box:\n"
                + "    values: list[int]\n",
                id="unverified-dataclass-decorator",
            ),
        ],
    )
    def test_UnverifiedOrAliasedImports_AreNotFlagged(
        self, write_package: _WritePackage, source: str
    ) -> None:
        files = write_package({"api.py": source})

        assert list(check_mutable_container_exposure(files)) == []

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "def pairs() -> tuple[list[int], ...]:\n    return ()\n",
                id="nested-list-inside-tuple",
            ),
            pytest.param(
                "from collections.abc import Sequence, Mapping, Callable\n"
                + "def a() -> Sequence[dict[str, int]]:\n    return ()\n"
                + "def b() -> Mapping[str, list[int]]:\n    return {}\n"
                + "def c() -> Callable[[], list[int]]:\n    return list\n",
                id="nested-mutable-inside-readonly-generics",
            ),
            pytest.param(
                "from collections.abc import (\n"
                + "    AsyncIterator, Generator, Iterable, Iterator, Mapping,\n"
                + "    Sequence, Set as AbstractSet,\n"
                + ")\n"
                + "def a() -> tuple[int, ...]:\n    return ()\n"
                + "def b() -> Sequence[int]:\n    return ()\n"
                + "def c() -> Mapping[str, int]:\n    return {}\n"
                + "def d() -> frozenset[str]:\n    return frozenset()\n"
                + "def e() -> AbstractSet[str]:\n    return frozenset()\n"
                + "def f() -> Iterable[int]:\n    return ()\n"
                + "def g() -> Iterator[int]:\n    return iter(())\n"
                + "def h() -> Generator[int, None, None]:\n    yield 1\n"
                + "def i() -> AsyncIterator[int]:\n    raise NotImplementedError\n"
                + "def j() -> bytes:\n    return b''\n",
                id="readonly-and-iterator-returns",
            ),
            pytest.param(
                "from dataclasses import InitVar, dataclass\n"
                + "from typing import ClassVar\n\n"
                + "@dataclass\n"
                + "class MutableA:\n"
                + "    items: list[int]\n\n"
                + "@dataclass(frozen=False)\n"
                + "class MutableB:\n"
                + "    items: list[int]\n\n"
                + "FLAG = True\n"
                + "@dataclass(frozen=FLAG)\n"
                + "class DynamicFrozen:\n"
                + "    items: list[int]\n\n"
                + "@dataclass(frozen=True)\n"
                + "class FrozenClean:\n"
                + "    shared: ClassVar[list[int]] = []\n"
                + '    quoted: "ClassVar[dict[str, int]]" = {}\n'
                + "    seed: InitVar[set[str]] = set()\n"
                + "    nested: tuple[list[int], ...] = ()\n",
                id="non-frozen-classvar-initvar-and-nested-field",
            ),
        ],
    )
    def test_ReadOnlyNestedGenericsNonFrozenAndClassVar_AreNotFlagged(
        self, write_package: _WritePackage, source: str
    ) -> None:
        files = write_package({"api.py": source})

        assert list(check_mutable_container_exposure(files)) == []

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                'def bad_surrogate() -> "\\ud800":\n    return None\n',
                id="surrogate-string-annotation",
            ),
            pytest.param(
                'def bad_syntax() -> "list[":\n    return None\n',
                id="unparseable-string-annotation",
            ),
            pytest.param(
                "def deep_union() -> " + "int | " * 400 + "str:\n    return ''\n",
                id="deep-union-no-recursion-error",
            ),
            pytest.param(
                ("from typing import Optional\n" + "def deep_opt() -> ")
                + "Optional[" * 400
                + "int"
                + "]" * 400
                + ":\n    return None\n",
                id="deep-optional-no-recursion-error",
            ),
            pytest.param(
                "class A(B):\n    def f(self) -> list[int]:\n        return []\n\n"
                + "class B(A):\n    pass\n",
                id="cyclic-inheritance-no-crash",
            ),
        ],
    )
    def test_MalformedAndDeepInputs_DoNotCrashOrFlag(
        self, write_package: _WritePackage, source: str
    ) -> None:
        files = write_package({"api.py": source})

        assert list(check_mutable_container_exposure(files)) == []

    def test_DeepInheritanceChainLeafFirst_DoesNotHitRecursionLimit(
        self, write_package: _WritePackage
    ) -> None:
        modules: dict[str, str] = {}
        depth = 400
        for index in range(depth - 1, -1, -1):
            if index == 0:
                modules["c0.py"] = "class C0:\n    pass\n"
            else:
                prev = index - 1
                body = (
                    "    def items(self) -> list[int]:\n        return []\n"
                    if index == depth - 1
                    else "    pass\n"
                )
                modules[f"c{index}.py"] = (
                    f"from pkg.c{prev} import C{prev}\n\n"
                    + f"class C{index}(C{prev}):\n{body}"
                )
        files = write_package(modules)

        assert list(check_mutable_container_exposure(files)) == []

    @pytest.mark.parametrize(
        "relative",
        [
            "tests/test_api.py",
            "src/pkg/test_api.py",
            "src/pkg/api_test.py",
            "conftest.py",
        ],
    )
    def test_TestFilesAndConftest_AreSkipped(
        self, tmp_path: Path, relative: str
    ) -> None:
        _ = (tmp_path / "pyproject.toml").write_text(
            "[tool.repostyle]\n", encoding="utf-8"
        )
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        source = (
            "from dataclasses import dataclass\n\n"
            + "def items() -> list[int]:\n    return []\n\n"
            + "@dataclass(frozen=True)\n"
            + "class Box:\n"
            + "    values: dict[str, int]\n"
        )
        _ = target.write_text(source, encoding="utf-8")

        assert list(check_mutable_container_exposure([(target, source)])) == []
