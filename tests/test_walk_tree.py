import ast
import inspect

import pytest

from repostyle.languages import walk_tree

_EVERY_SHAPE = """\
type Pair[T: int = int, *Ts, **P] = tuple[T, *Ts]


@decorator(lambda x, /, *a, k=1, **kw: x)
async def run(value: int = 0) -> None:
    match value:
        case [1, *rest] | {"key": _, **others} if rest:
            pass
        case Point(x=0) as point:
            del point
    async with lock as (a, b):
        async for item in items:
            yield f"{item!r:>{width}}" + t"{item}"
    try:
        raise Error from None
    except* (KeyError, ValueError) as error:
        global name
    finally:
        print([y for x in z if x for y in x], {k: v for k, v in pairs})
"""


class TestWalkTree:
    @pytest.mark.parametrize(
        "source", [_EVERY_SHAPE, inspect.getsource(ast)], ids=["shapes", "ast_module"]
    )
    def test_Source_MatchesAstWalkByIdentityAndOrder(self, source: str) -> None:
        tree = ast.parse(source)
        walked = walk_tree(tree)
        expected = tuple(ast.walk(tree))
        assert len(walked) == len(expected)
        assert all(node is other for node, other in zip(walked, expected, strict=True))
