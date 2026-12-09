from pathlib import Path

import pytest

from repostyle.rules import RS_ARGUMENT_MUTATION, check_argument_mutation
from repostyle.runner import lint_package, resolve_enabled_rules


class TestArgumentMutationScopes:
    @pytest.mark.parametrize(
        ("source", "line", "expected_fragment"),
        [
            pytest.param(
                "def outer():\n"
                + "    chosen = []\n"
                + "    def inner(item):\n"
                + "        chosen.append(item)\n"
                + "    return inner\n",
                4,
                "mutates enclosing local 'chosen' via 'chosen.append()'",
                id="closure-list-literal",
            ),
            pytest.param(
                "from collections import defaultdict\n"
                + "def outer():\n"
                + "    groups = defaultdict(list)\n"
                + "    def inner(key):\n"
                + "        groups.pop(key, None)\n"
                + "    return inner\n",
                5,
                "mutates enclosing local 'groups' via 'groups.pop()'",
                id="closure-constructor",
            ),
            pytest.param(
                "def outer():\n"
                + "    parent = {}\n"
                + "    def find(key):\n"
                + "        parent[key] = key\n"
                + "    return find\n",
                4,
                "mutates enclosing local 'parent' via subscript assignment",
                id="closure-subscript-store",
            ),
            pytest.param(
                "def outer():\n"
                + "    started: set[str] = set()\n"
                + "    def middle():\n"
                + "        def start(key: str) -> None:\n"
                + "            started.add(key)\n"
                + "        return start\n"
                + "    return middle\n",
                5,
                "mutates enclosing local 'started' via 'started.add()'",
                id="doubly-nested-closure",
            ),
            pytest.param(
                "def outer(items: list[int]):\n"
                + "    def inner(value: int) -> None:\n"
                + "        items.append(value)\n"
                + "    return inner\n",
                3,
                "mutates enclosing local 'items' via 'items.append()'",
                id="closure-mutating-outer-parameter",
            ),
            pytest.param(
                "def outer(items: list[int]):\n"
                + "    def inner(first=items.pop()):\n"
                + "        return first\n"
                + "    return inner\n",
                2,
                "mutates parameter 'items' via 'items.pop()'",
                id="nested-def-default-mutation",
            ),
            pytest.param(
                "def outer(items: list[int]):\n"
                + "    def inner(*, first=items.pop()):\n"
                + "        return first\n"
                + "    return inner\n",
                2,
                "mutates parameter 'items' via 'items.pop()'",
                id="nested-def-kw-default-mutation",
            ),
            pytest.param(
                "def outer(items: list[int]):\n"
                + "    @register(items.pop())\n"
                + "    def inner():\n"
                + "        return 1\n"
                + "    return inner\n",
                2,
                "mutates parameter 'items' via 'items.pop()'",
                id="nested-def-decorator-mutation",
            ),
            pytest.param(
                "def outer(items: list[int]):\n"
                + "    return lambda first=items.pop(): first\n",
                2,
                "mutates parameter 'items' via 'items.pop()'",
                id="lambda-default-mutation",
            ),
            pytest.param(
                "def outer(data: list[int]):\n"
                + "    class Local:\n"
                + "        @deco(data.pop())\n"
                + "        def method(self):\n"
                + "            return 1\n"
                + "    return Local\n",
                3,
                "mutates parameter 'data' via 'data.pop()'",
                id="nested-class-method-decorator-mutation",
            ),
            pytest.param(
                "def outer(data: list[int]):\n"
                + "    class Local:\n"
                + "        def method(self, first=data.pop()):\n"
                + "            return first\n"
                + "    return Local\n",
                3,
                "mutates parameter 'data' via 'data.pop()'",
                id="nested-class-method-default-mutation",
            ),
        ],
    )
    def test_ClosureAndDefinitionTimeMutation_IsFlagged(
        self, source: str, line: int, expected_fragment: str
    ) -> None:
        violations = list(check_argument_mutation(Path("pkg/mod.py"), source))

        assert [(v.rule, v.line) for v in violations] == [(RS_ARGUMENT_MUTATION, line)]
        assert expected_fragment in violations[0].message

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "def outer():\n"
                + "    items = []\n"
                + "    def inner():\n"
                + "        items = []\n"
                + "        items.append(1)\n"
                + "        return items\n"
                + "    return inner\n",
                id="shadowed-enclosing-local",
            ),
            pytest.param(
                "def outer():\n"
                + "    hasher = make_hasher()\n"
                + "    def feed(chunk: bytes) -> None:\n"
                + "        hasher.update(chunk)\n"
                + "    return feed\n",
                id="enclosing-non-collection-method-call",
            ),
            pytest.param(
                "def outer(x: list[int]):\n"
                + "    def inner():\n"
                + "        global x\n"
                + "        x.append(1)\n"
                + "        x[0] = 2\n"
                + "    return inner\n",
                id="global-declaration-stops-closure-lookup",
            ),
            pytest.param(
                "def outer(x: list[int]):\n"
                + "    def middle():\n"
                + "        x = make_custom()\n"
                + "        def inner():\n"
                + "            nonlocal x\n"
                + "            x.append(1)\n"
                + "        return inner\n"
                + "    return middle\n",
                id="nonlocal-points-to-non-mutable-middle",
            ),
            pytest.param(
                "def outer(x: dict[str, int]):\n"
                + "    def inner(**x):\n"
                + "        x['a'] = 1\n"
                + "    return inner\n",
                id="inner-kwargs-stops-closure-lookup",
            ),
            pytest.param(
                "def outer(x: list[int]):\n"
                + "    def inner(*x):\n"
                + "        x[0] = 1\n"
                + "    return inner\n",
                id="inner-vararg-stops-closure-lookup",
            ),
            pytest.param(
                "def outer():\n"
                + "    def middle():\n"
                + "        global shared\n"
                + "        shared = []\n"
                + "        def inner():\n"
                + "            shared.append(1)\n"
                + "        return inner\n"
                + "    return middle\n",
                id="global-assignment-in-middle-not-enclosing-local",
            ),
            pytest.param(
                "def outer(data: list[int]):\n"
                + "    def middle():\n"
                + "        global data\n"
                + "        def inner():\n"
                + "            data.append(1)\n"
                + "        return inner\n"
                + "    return middle\n",
                id="intervening-global-blocks-descendant-lookup",
            ),
            pytest.param(
                "def outer(data: list[int]):\n"
                + "    def middle():\n"
                + "        nonlocal data\n"
                + "        data = make_custom()\n"
                + "        def inner():\n"
                + "            data.append(1)\n"
                + "        return inner\n"
                + "    return middle\n",
                id="intervening-rebound-nonlocal-blocks-descendant-lookup",
            ),
            pytest.param(
                "def outer(data: list[int]):\n"
                + "    class Local:\n"
                + "        data = []\n"
                + "        @deco(data.pop())\n"
                + "        def method(self):\n"
                + "            return 1\n"
                + "    return Local\n",
                id="nested-class-attribute-shadows-outer-param",
            ),
            pytest.param(
                "data = [1]\n"
                + "def outer(data: list[int]):\n"
                + "    class Local:\n"
                + "        global data\n"
                + "        def method(self, first=data.pop()):\n"
                + "            return first\n"
                + "    return Local\n",
                id="nested-class-global-blocks-method-default",
            ),
            pytest.param(
                "data = [1]\n"
                + "def outer(data: list[int]):\n"
                + "    class Local:\n"
                + "        global data\n"
                + "        @deco(data.pop())\n"
                + "        def method(self):\n"
                + "            return 1\n"
                + "    return Local\n",
                id="nested-class-global-blocks-method-decorator",
            ),
            pytest.param(
                "data = [1]\n"
                + "def outer(data: list[int]):\n"
                + "    class Local:\n"
                + "        global data\n"
                + "        def method(self):\n"
                + "            data.append(1)\n"
                + "    return Local\n",
                id="nested-class-global-blocks-method-body",
            ),
            pytest.param(
                "def grandparent(data: list[int]):\n"
                + "    def outer():\n"
                + "        class Local:\n"
                + "            nonlocal data\n"
                + "            def method(self, first=data.pop()):\n"
                + "                data.append(1)\n"
                + "                return first\n"
                + "        return Local\n"
                + "    return outer\n",
                id="nested-class-nonlocal-blocks-lookup",
            ),
            pytest.param(
                "def outer(items: list[int]):\n"
                + "    def reset():\n"
                + "        nonlocal items\n"
                + "        items = []\n"
                + "    reset()\n"
                + "    items.append(1)\n",
                id="nested-nonlocal-rebinds-outer-parameter",
            ),
            pytest.param(
                "def outer(setattr):\n"
                + "    def inner(obj):\n"
                + "        setattr(obj, 'flag', True)\n"
                + "    return inner\n",
                id="enclosing-binding-shadows-setattr",
            ),
            pytest.param(
                "def outer(data: list[int]):\n"
                + "    class Local:\n"
                + "        def first(self, x=(data := [])):\n"
                + "            return x\n"
                + "        @deco(data.pop())\n"
                + "        def second(self):\n"
                + "            return 1\n"
                + "    return Local\n",
                id="method-default-walrus-counts-as-class-local",
            ),
            pytest.param(
                "def outer(data: list[int]):\n"
                + "    class Local:\n"
                + "        @deco(data := [])\n"
                + "        def first(self):\n"
                + "            return 1\n"
                + "        def second(self, x=data.pop()):\n"
                + "            return x\n"
                + "    return Local\n",
                id="method-decorator-walrus-counts-as-class-local",
            ),
        ],
    )
    def test_ScopeBarriersAndShadowing_AreNotFlagged(self, source: str) -> None:
        assert list(check_argument_mutation(Path("pkg/mod.py"), source)) == []

    def test_DeeplyNestedExpression_DoesNotHitRecursionLimit(self) -> None:
        expression = " + ".join(["x"] * 1200)
        source = f"def total(x: int) -> int:\n    return {expression}\n"

        assert list(check_argument_mutation(Path("pkg/mod.py"), source)) == []

    def test_DeepUnionAnnotation_DoesNotHitRecursionLimit(self) -> None:
        deep_union = " | ".join(["int"] * 1200)
        source = f"def accept(x: {deep_union}) -> None:\n    pass\n"

        assert list(check_argument_mutation(Path("pkg/mod.py"), source)) == []

    def test_SurrogateStringAnnotation_DoesNotCrash(self) -> None:
        source = 'def accept(x: "\\ud800") -> None:\n    x.append(1)\n'

        assert list(check_argument_mutation(Path("pkg/mod.py"), source)) == []

    def test_SurrogateStringAnnotation_FullPackageLintDoesNotCrash(
        self, tmp_path: Path
    ) -> None:
        _ = (tmp_path / "pyproject.toml").write_text(
            "[tool.repostyle]\n", encoding="utf-8"
        )
        mod = tmp_path / "src" / "pkg" / "surrogate.py"
        mod.parent.mkdir(parents=True)
        _ = mod.write_text(
            'def accept(x: "\\ud800") -> None:\n    pass\n', encoding="utf-8"
        )

        _ = lint_package([mod], resolve_enabled_rules(None))
