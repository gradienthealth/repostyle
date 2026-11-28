from pathlib import Path

import pytest

from repostyle.rules import (
    RS_ARG_DESCRIBED_IN_PROSE,
    RS_DOC_VALUE_SIGNAL,
    check_arg_described_in_prose,
    check_doc_value_signal,
    check_raise_described_in_prose,
    check_raises_section_incomplete,
    check_return_described_in_prose,
)

_SRC = Path("src/x.py")


class TestCheckDocValueSignal:
    @pytest.mark.parametrize(
        "source",
        [
            "def process(data):\n"
            "    for item in data:\n"
            "        if item:\n"
            "            if item.ok:\n"
            "                return item\n",
        ],
        ids=["complexity-floor"],
    )
    def test_NonTrivialUndocumentedFunction_FlagsPresence(self, source: str) -> None:
        violations = _check(source)
        assert len(violations) == 1
        assert violations[0].rule == RS_DOC_VALUE_SIGNAL
        assert "no docstring" in violations[0].message

    def test_TrivialFunction_NoViolation(self) -> None:
        assert _check("def add(a, b):\n    return a + b\n") == []

    def test_UndocumentedManyParameterTrivialFunction_NoViolation(self) -> None:
        assert _check("def render(a, b, c, d):\n    return a\n") == []

    def test_DocumentedManyParameterFunctionWithoutArgs_NoViolation(self) -> None:
        source = (
            "def configure(a, b, c, d) -> None:\n"
            '    """Set up the thing."""\n'
            "    return\n"
        )
        assert _check(source) == []

    def test_DocumentedScalarReturn_NoReturnsViolation(self) -> None:
        source = (
            'def url(self) -> str:\n    """Return the URL."""\n    return self._u\n'
        )
        assert _check(source) == []

    def test_DocumentedTupleReturn_FlagsReturns(self) -> None:
        source = (
            "def plan(target) -> tuple[int, int]:\n"
            '    """Plan the reconcile."""\n'
            "    return target, 0\n"
        )
        violations = _check(source)
        assert len(violations) == 1
        assert "`Returns:`" in violations[0].message

    def test_TupleReturnWithReturnsSection_NoViolation(self) -> None:
        source = (
            "def plan(target) -> tuple[int, int]:\n"
            '    """Plan the reconcile.\n'
            "\n"
            "    Returns:\n"
            "        the target and the current count.\n"
            '    """\n'
            "    return target, 0\n"
        )
        assert _check(source) == []

    @pytest.mark.parametrize(
        "annotation",
        ["tuple[int, ...]", "tuple[int, str, ...]"],
        ids=["homogeneous", "multi-type"],
    )
    def test_VariadicTupleReturn_NoReturnsViolation(self, annotation: str) -> None:
        source = (
            f"def items(n) -> {annotation}:\n"
            '    """Return the items."""\n'
            "    return (n,)\n"
        )
        assert _check(source) == []

    @pytest.mark.parametrize(
        ("source", "path"),
        [
            ("def _helper(a, b, c, d, e):\n    return a\n", _SRC),
            ("def test_it(a, b, c, d):\n    assert a\n", _SRC),
            ("def render(a, b, c, d):\n    return a\n", Path("tests/test_x.py")),
            ("def render(a, b, c, d):\n    return a\n", Path("README.md")),
            (
                "from typing import overload\n@overload\ndef render(a, b, c, d): ...\n",
                _SRC,
            ),
        ],
        ids=["private-name", "test-name", "test-file", "non-python", "overload"],
    )
    def test_ExcludedDefinition_NoViolation(self, source: str, path: Path) -> None:
        assert _check(source, path) == []


class TestCheckArgDescribedInProse:
    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            (
                "def fetch(handle):\n"
                '    """Open a connection.\n'
                "\n"
                "    The `handle` selects which pool to draw from.\n"
                '    """\n'
                "    return handle\n",
                {"handle"},
            ),
            (
                "def fetch(handle, pool):\n"
                '    """Open a connection.\n'
                "\n"
                "    The `pool` is chosen lazily.\n"
                "\n"
                "    Args:\n"
                "        handle: the connection handle.\n"
                '    """\n'
                "    return handle\n",
                {"pool"},
            ),
            (
                "def merge(left, right):\n"
                '    """Combine two sequences.\n'
                "\n"
                "    The `left` wins ties; the `right` fills gaps.\n"
                '    """\n'
                "    return left\n",
                {"left", "right"},
            ),
            (
                "def read(count):\n"
                '    """Read a chunk.\n'
                "\n"
                "    Sizes the `buffer in bytes. The `count` is the item total.\n"
                '    """\n'
                "    return count\n",
                {"count"},
            ),
        ],
        ids=["single", "args-section-omits-it", "several", "unbalanced-backtick"],
    )
    def test_ParamDescribedInBodyProse_FlagsEach(
        self, source: str, expected: set[str]
    ) -> None:
        violations = _check_arg(source)
        assert len(violations) == len(expected)
        assert all(
            v.rule == RS_ARG_DESCRIBED_IN_PROSE and "`Args:`" in v.message
            for v in violations
        )
        assert all(
            any(f"parameter '{name}'" in v.message for v in violations)
            for name in expected
        )

    @pytest.mark.parametrize(
        "source",
        [
            'def fetch(handle):\n    """Open the `handle` connection."""\n'
            "    return handle\n",
            "def fetch(handle):\n"
            '    """Open a connection.\n'
            "\n"
            "    The handle selects which pool to draw from.\n"
            '    """\n'
            "    return handle\n",
            "def fetch(handle):\n"
            '    """Open a connection.\n'
            "\n"
            "    Args:\n"
            "        handle: which pool to draw from.\n"
            '    """\n'
            "    return handle\n",
            'def fetch(handle):\n    """Open a connection."""\n    return handle\n',
            "def run(path):\n"
            '    """Reflow the findings in `path`.\n'
            "\n"
            "    A no-op unless `path` is a Python file.\n"
            '    """\n'
            "    return path\n",
            "def changed(path, base):\n"
            '    """Return the lines `path` adds versus `base`.\n'
            "\n"
            "    Return nothing when `base` is unknown or `path` is untracked.\n"
            '    """\n'
            "    return base\n",
        ],
        ids=[
            "only-in-summary",
            "not-backticked",
            "documented-in-args",
            "no-body",
            "object-not-subject",
            "listed-mid-clause",
        ],
    )
    def test_ParamNotDescribedInBodyProse_NoViolation(self, source: str) -> None:
        assert _check_arg(source) == []

    def test_ParamOpeningWrappedLineMidSentence_NoViolation(self) -> None:
        """The verdict does not shift with where the body prose wraps."""
        # `base` opens a wrapped continuation line but sits mid-sentence (a
        # comma precedes it), so it is not the subject.
        source = (
            "def diff(path, base):\n"
            '    """Return the changed lines.\n\n'
            "    Return None when the set is untrusted — git is unavailable,\n"
            "    `base` is unknown, or path is untracked — so the caller\n"
            "    reports every finding.\n"
            '    """\n    return path\n'
        )
        assert _check_arg(source) == []

    @pytest.mark.parametrize(
        ("source", "path"),
        [
            (
                "def _fetch(handle):\n"
                '    """Open a connection.\n\n    The `handle` picks a pool.\n'
                '    """\n    return handle\n',
                _SRC,
            ),
            (
                "def test_fetch(handle):\n"
                '    """Open a connection.\n\n    The `handle` picks a pool.\n'
                '    """\n    return handle\n',
                _SRC,
            ),
            (
                "def fetch(handle):\n"
                '    """Open a connection.\n\n    The `handle` picks a pool.\n'
                '    """\n    return handle\n',
                Path("tests/test_x.py"),
            ),
            (
                "from typing import overload\n"
                "@overload\n"
                "def fetch(handle):\n"
                '    """Open a connection.\n\n    The `handle` picks a pool.\n'
                '    """\n',
                _SRC,
            ),
        ],
        ids=["private-name", "test-name", "test-file", "overload"],
    )
    def test_ExcludedDefinition_NoViolation(self, source: str, path: Path) -> None:
        assert _check_arg(source, path) == []


def _check(source: str, path: Path = _SRC) -> list:
    return list(check_doc_value_signal(path, source))


def _check_arg(source: str, path: Path = _SRC) -> list:
    return list(check_arg_described_in_prose(path, source))


def _check_raise(source: str, path: Path = _SRC) -> list:
    return list(check_raise_described_in_prose(path, source))


def _check_raises_incomplete(source: str, path: Path = _SRC) -> list:
    return list(check_raises_section_incomplete(path, source))


def _check_return(source: str, path: Path = _SRC) -> list:
    return list(check_return_described_in_prose(path, source))
