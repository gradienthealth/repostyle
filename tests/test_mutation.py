from pathlib import Path

import pytest

from repostyle.explain import explain_rule
from repostyle.rules import RS_ARGUMENT_MUTATION, check_argument_mutation
from repostyle.runner import lint_path, resolve_enabled_rules


class TestCheckArgumentMutation:
    @pytest.mark.parametrize(
        ("source", "line", "expected_fragment"),
        [
            pytest.param(
                "def add(items: list[int], value: int) -> None:\n"
                "    items.append(value)\n",
                2,
                "mutates parameter 'items' via 'items.append()'",
                id="list-method",
            ),
            pytest.param(
                "def merge(target: dict[str, int], key: str, value: int) -> None:\n"
                "    target.setdefault(key, value)\n",
                2,
                "mutates parameter 'target' via 'target.setdefault()'",
                id="dict-method",
            ),
            pytest.param(
                "def track(seen: set[str], value: str) -> None:\n    seen.add(value)\n",
                2,
                "mutates parameter 'seen' via 'seen.add()'",
                id="set-method",
            ),
            pytest.param(
                "def push(buf: bytearray) -> None:\n    buf.extend(b'ab')\n",
                2,
                "mutates parameter 'buf' via 'buf.extend()'",
                id="bytearray-method",
            ),
            pytest.param(
                "import collections\n"
                "def bump(counts: collections.Counter[str]) -> None:\n"
                "    counts.subtract(['a'])\n",
                3,
                "mutates parameter 'counts' via 'counts.subtract()'",
                id="qualified-counter-method",
            ),
            pytest.param(
                "from collections import deque\n"
                "def take(queue: deque[int]) -> int:\n"
                "    return queue.popleft()\n",
                3,
                "mutates parameter 'queue' via 'queue.popleft()'",
                id="deque-method",
            ),
            pytest.param(
                "from collections.abc import MutableMapping\n"
                "def drop(mapping: MutableMapping[str, int]) -> None:\n"
                "    mapping.clear()\n",
                3,
                "mutates parameter 'mapping' via 'mapping.clear()'",
                id="mutable-mapping-method",
            ),
            pytest.param(
                "def push(items: list[int] | None) -> None:\n"
                "    if items is not None:\n"
                "        items.append(1)\n",
                3,
                "mutates parameter 'items' via 'items.append()'",
                id="optional-union-pipe-list",
            ),
            pytest.param(
                "from typing import Optional\n"
                "def push(items: Optional[list[int]]) -> None:\n"
                "    if items is not None:\n"
                "        items.sort()\n",
                4,
                "mutates parameter 'items' via 'items.sort()'",
                id="typing-optional-list",
            ),
            pytest.param(
                'def push(items: "list[int]") -> None:\n    items.reverse()\n',
                2,
                "mutates parameter 'items' via 'items.reverse()'",
                id="string-annotation-list",
            ),
            pytest.param(
                "def put(mapping, key, value):\n    mapping[key] = value\n",
                2,
                "mutates parameter 'mapping' via subscript assignment",
                id="subscript-store-unannotated",
            ),
            pytest.param(
                "def bump(counts, key):\n    counts[key] += 1\n",
                2,
                "mutates parameter 'counts' via subscript assignment",
                id="subscript-augassign",
            ),
            pytest.param(
                "def drop(mapping, key):\n    del mapping[key]\n",
                2,
                "mutates parameter 'mapping' via subscript deletion",
                id="subscript-delete",
            ),
            pytest.param(
                "def tag(arguments, value):\n    arguments.mode = value\n",
                2,
                "mutates parameter 'arguments' via attribute assignment",
                id="attribute-store",
            ),
            pytest.param(
                "def clear_flag(arguments):\n    del arguments.mode\n",
                2,
                "mutates parameter 'arguments' via attribute deletion",
                id="attribute-delete",
            ),
            pytest.param(
                "def configure(namespace, value):\n"
                "    setattr(namespace, 'flag', value)\n",
                2,
                "mutates parameter 'namespace' via 'setattr()'",
                id="setattr-call",
            ),
            pytest.param(
                "def unconfigure(namespace):\n    delattr(namespace, 'flag')\n",
                2,
                "mutates parameter 'namespace' via 'delattr()'",
                id="delattr-call",
            ),
            pytest.param(
                "def trim(seen: set[str], other: set[str]) -> None:\n"
                "    seen.difference_update(other)\n",
                2,
                "mutates parameter 'seen' via 'seen.difference_update()'",
                id="set-difference-update",
            ),
            pytest.param(
                "def narrow(seen: set[str], other: set[str]) -> None:\n"
                "    seen.intersection_update(other)\n",
                2,
                "mutates parameter 'seen' via 'seen.intersection_update()'",
                id="set-intersection-update",
            ),
            pytest.param(
                "def xor(seen: set[str], other: set[str]) -> None:\n"
                "    seen.symmetric_difference_update(other)\n",
                2,
                "mutates parameter 'seen' via 'seen.symmetric_difference_update()'",
                id="set-symmetric-difference-update",
            ),
            pytest.param(
                "from collections import deque\n"
                "def shift(queue: deque[int]) -> None:\n"
                "    queue.rotate(1)\n",
                3,
                "mutates parameter 'queue' via 'queue.rotate()'",
                id="deque-rotate",
            ),
            pytest.param(
                "def poke(items: list[int]) -> None:\n    items.__setitem__(0, 1)\n",
                2,
                "mutates parameter 'items' via 'items.__setitem__()'",
                id="dunder-setitem",
            ),
            pytest.param(
                "def drop(mapping: dict[str, int]) -> None:\n"
                "    mapping.__delitem__('k')\n",
                2,
                "mutates parameter 'mapping' via 'mapping.__delitem__()'",
                id="dunder-delitem",
            ),
            pytest.param(
                "def grow(items: list[int]) -> None:\n    items.__iadd__([1])\n",
                2,
                "mutates parameter 'items' via 'items.__iadd__()'",
                id="dunder-iadd",
            ),
            pytest.param(
                "def merge(mapping: dict[str, int]) -> None:\n"
                "    mapping.__ior__({'a': 1})\n",
                2,
                "mutates parameter 'mapping' via 'mapping.__ior__()'",
                id="dunder-ior",
            ),
            pytest.param(
                "def fill(obj, values):\n    return [0 for obj[0] in values]\n",
                2,
                "mutates parameter 'obj' via subscript assignment",
                id="comprehension-subscript-target",
            ),
            pytest.param(
                "def fill(obj, values):\n    return [0 for obj.attr in values]\n",
                2,
                "mutates parameter 'obj' via attribute assignment",
                id="comprehension-attribute-target",
            ),
            pytest.param(
                "def fill(obj, values):\n    for obj[0] in values:\n        pass\n",
                2,
                "mutates parameter 'obj' via subscript assignment",
                id="for-loop-subscript-target",
            ),
            pytest.param(
                "def tag(obj):\n    obj.attr: int = 1\n",
                2,
                "mutates parameter 'obj' via attribute assignment",
                id="annassign-with-value-attribute",
            ),
            pytest.param(
                "def outer(items: list[int]):\n"
                "    def inner(first=items.pop()):\n"
                "        return first\n"
                "    return inner\n",
                2,
                "mutates parameter 'items' via 'items.pop()'",
                id="nested-def-default-mutation",
            ),
            pytest.param(
                "def outer(items: list[int]):\n"
                "    def inner(*, first=items.pop()):\n"
                "        return first\n"
                "    return inner\n",
                2,
                "mutates parameter 'items' via 'items.pop()'",
                id="nested-def-kw-default-mutation",
            ),
            pytest.param(
                "def outer(items: list[int]):\n"
                "    @register(items.pop())\n"
                "    def inner():\n"
                "        return 1\n"
                "    return inner\n",
                2,
                "mutates parameter 'items' via 'items.pop()'",
                id="nested-def-decorator-mutation",
            ),
            pytest.param(
                "def outer(items: list[int]):\n"
                "    return lambda first=items.pop(): first\n",
                2,
                "mutates parameter 'items' via 'items.pop()'",
                id="lambda-default-mutation",
            ),
        ],
    )
    def test_ParameterMutation_IsFlagged(
        self, source: str, line: int, expected_fragment: str
    ) -> None:
        violations = list(check_argument_mutation(Path("pkg/mod.py"), source))

        assert [(v.rule, v.line) for v in violations] == [(RS_ARGUMENT_MUTATION, line)]
        assert expected_fragment in violations[0].message
        assert "return a new value or keep mutable state on a class" in (
            violations[0].message
        )

    @pytest.mark.parametrize(
        ("source", "line", "expected_fragment"),
        [
            pytest.param(
                "def outer():\n"
                "    chosen = []\n"
                "    def inner(item):\n"
                "        chosen.append(item)\n"
                "    return inner\n",
                4,
                "mutates enclosing local 'chosen' via 'chosen.append()'",
                id="closure-list-literal",
            ),
            pytest.param(
                "from collections import defaultdict\n"
                "def outer():\n"
                "    groups = defaultdict(list)\n"
                "    def inner(key):\n"
                "        groups.pop(key, None)\n"
                "    return inner\n",
                5,
                "mutates enclosing local 'groups' via 'groups.pop()'",
                id="closure-constructor",
            ),
            pytest.param(
                "def outer():\n"
                "    parent = {}\n"
                "    def find(key):\n"
                "        parent[key] = key\n"
                "    return find\n",
                4,
                "mutates enclosing local 'parent' via subscript assignment",
                id="closure-subscript-store",
            ),
            pytest.param(
                "def outer():\n"
                "    started: set[str] = set()\n"
                "    def middle():\n"
                "        def start(key: str) -> None:\n"
                "            started.add(key)\n"
                "        return start\n"
                "    return middle\n",
                5,
                "mutates enclosing local 'started' via 'started.add()'",
                id="doubly-nested-closure",
            ),
            pytest.param(
                "def outer(items: list[int]):\n"
                "    def inner(value: int) -> None:\n"
                "        items.append(value)\n"
                "    return inner\n",
                3,
                "mutates enclosing local 'items' via 'items.append()'",
                id="closure-mutating-outer-parameter",
            ),
        ],
    )
    def test_EnclosingLocalMutation_IsFlaggedOnlyInInnerFunction(
        self, source: str, line: int, expected_fragment: str
    ) -> None:
        violations = list(check_argument_mutation(Path("pkg/mod.py"), source))

        assert [(v.rule, v.line) for v in violations] == [(RS_ARGUMENT_MUTATION, line)]
        assert expected_fragment in violations[0].message

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "def add(items: list[int], value: int) -> list[int]:\n"
                "    items = list(items)\n"
                "    items.append(value)\n"
                "    return items\n",
                id="rebound-list-parameter",
            ),
            pytest.param(
                "def tag(arguments):\n"
                "    arguments = copy_args(arguments)\n"
                "    arguments.flag = True\n"
                "    return arguments\n",
                id="rebound-attribute-parameter",
            ),
            pytest.param(
                "def outer():\n"
                "    items = []\n"
                "    def inner():\n"
                "        items = []\n"
                "        items.append(1)\n"
                "        return items\n"
                "    return inner\n",
                id="shadowed-enclosing-local",
            ),
            pytest.param(
                "def update_digest(digest, chunk: bytes) -> None:\n"
                "    digest.update(chunk)\n",
                id="unannotated-method-call",
            ),
            pytest.param(
                "def update_digest(digest: Hasher, chunk: bytes) -> None:\n"
                "    digest.update(chunk)\n",
                id="non-collection-annotation-method-call",
            ),
            pytest.param(
                "from collections.abc import Mapping\n"
                "def inspect(data: Mapping[str, list[int]]) -> None:\n"
                "    data.update({})\n",
                id="immutable-outer-annotation-with-mutable-inner-arg",
            ),
            pytest.param(
                "def outer():\n"
                "    hasher = make_hasher()\n"
                "    def feed(chunk: bytes) -> None:\n"
                "        hasher.update(chunk)\n"
                "    return feed\n",
                id="enclosing-non-collection-method-call",
            ),
            pytest.param(
                "class Holder:\n"
                "    def set_value(self, value: int) -> None:\n"
                "        self.value = value\n"
                "    @classmethod\n"
                "    def configure(cls, value: int) -> None:\n"
                "        cls.default = value\n"
                "    def __new__(mcs, name, bases, ns):\n"
                "        mcs.last = name\n",
                id="self-cls-mcs-excluded",
            ),
            pytest.param(
                "def forward(**kwargs: object) -> object:\n"
                "    kwargs['extra'] = 1\n"
                "    return kwargs\n",
                id="kwargs-excluded",
            ),
            pytest.param(
                "def collect(items: list[int], groups: list[list[int]]) -> list[None]:\n"
                "    return [items.append(1) for items in groups]\n",
                id="comprehension-shadowed-target",
            ),
            pytest.param(
                "def outer(x: list[int]):\n"
                "    def inner():\n"
                "        global x\n"
                "        x.append(1)\n"
                "        x[0] = 2\n"
                "    return inner\n",
                id="global-declaration-stops-closure-lookup",
            ),
            pytest.param(
                "def outer(x: list[int]):\n"
                "    def middle():\n"
                "        x = make_custom()\n"
                "        def inner():\n"
                "            nonlocal x\n"
                "            x.append(1)\n"
                "        return inner\n"
                "    return middle\n",
                id="nonlocal-points-to-non-mutable-middle",
            ),
            pytest.param(
                "def outer(x: dict[str, int]):\n"
                "    def inner(**x):\n"
                "        x['a'] = 1\n"
                "    return inner\n",
                id="inner-kwargs-stops-closure-lookup",
            ),
            pytest.param(
                "def outer(x: list[int]):\n"
                "    def inner(*x):\n"
                "        x[0] = 1\n"
                "    return inner\n",
                id="inner-vararg-stops-closure-lookup",
            ),
            pytest.param(
                "def outer():\n"
                "    def middle():\n"
                "        global shared\n"
                "        shared = []\n"
                "        def inner():\n"
                "            shared.append(1)\n"
                "        return inner\n"
                "    return middle\n",
                id="global-assignment-in-middle-not-enclosing-local",
            ),
            pytest.param(
                "def annotate_only(obj):\n    obj.attr: int\n    obj[0]: str\n",
                id="annassign-without-value-is-not-store",
            ),
        ],
    )
    def test_ExemptOrPureCode_IsNotFlagged(self, source: str) -> None:
        assert list(check_argument_mutation(Path("pkg/mod.py"), source)) == []

    def test_DeeplyNestedExpression_DoesNotHitRecursionLimit(self) -> None:
        expression = " + ".join(["x"] * 1200)
        source = f"def total(x: int) -> int:\n    return {expression}\n"

        assert list(check_argument_mutation(Path("pkg/mod.py"), source)) == []

    @pytest.mark.parametrize(
        "path",
        [
            Path("tests/unit/test_mod.py"),
            Path("pkg/test_mod.py"),
            Path("conftest.py"),
        ],
        ids=["tests-dir", "test-prefix", "conftest"],
    )
    def test_TestFile_IsSkipped(self, path: Path) -> None:
        source = "def mutate(items: list[int]) -> None:\n    items.append(1)\n"

        assert list(check_argument_mutation(path, source)) == []

    def test_InlineSuppression_SilencesFinding(self, tmp_path: Path) -> None:
        target = tmp_path / "formatter.py"
        target.write_text(
            "def format_record(record):\n"
            f"    record.extra = 1  # style: ignore[{RS_ARGUMENT_MUTATION}]\n",
            encoding="utf-8",
        )

        assert lint_path(target, {RS_ARGUMENT_MUTATION}) == []

    def test_DefaultSelectionAndExplainCard_IncludeRule(self) -> None:
        assert RS_ARGUMENT_MUTATION in resolve_enabled_rules(None)
        card = explain_rule(RS_ARGUMENT_MUTATION)
        assert card is not None
        assert f"{RS_ARGUMENT_MUTATION}  argument-mutation  (warning)" in card
