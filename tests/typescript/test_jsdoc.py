from pathlib import Path

import pytest

from repostyle.rules import (
    RS_TERMINAL_PUNCTUATION,
    check_acronym_casing_in_docstrings,
    check_disfavored_gcp_term_in_docstrings,
    check_docstring_terminal_punctuation,
    check_double_space_after_period,
    check_filler_docstring_opening,
    check_imperative_docstring_opening,
    check_nonstandard_dash_in_docstrings,
)
from repostyle.runner import fix_path

_PATH = Path("web/src/widget.ts")

_DOCUMENTED = """\
/**
 * Returns the {@link Item} rows held, wrapped
 * onto a second line.
 *
 * The count is read under the lock.
 *
 * - one item
 * - another item
 *
 * ## Heading
 *
 * | gcp | gcp |
 *
 * ```ts
 * const gcp = widget.count()
 * ```
 *
 * @param {string} gcp - The rows to count.
 * @param [limit] - The most rows to read.
 * @returns The count.
 * @example
 * const gcp = 1
 *
 * count(gcp)
 */
"""


class TestJsdocSegmentation:
    def test_WellFormedComment_HasNoFindings(self) -> None:
        checks = (
            check_docstring_terminal_punctuation,
            check_disfavored_gcp_term_in_docstrings,
            check_nonstandard_dash_in_docstrings,
            check_double_space_after_period,
            check_filler_docstring_opening,
            check_imperative_docstring_opening,
        )
        found = [v for check in checks for v in check(_PATH, _DOCUMENTED)]
        assert found == []

    def test_UnpunctuatedProse_FlagsSummaryAndBody(self) -> None:
        source = _DOCUMENTED.replace("second line.", "second line").replace(
            "the lock.", "the lock"
        )
        violations = list(check_docstring_terminal_punctuation(_PATH, source))
        assert [(v.rule, v.line) for v in violations] == [
            (RS_TERMINAL_PUNCTUATION, 3),
            (RS_TERMINAL_PUNCTUATION, 5),
        ]

    def test_TagDescription_IsProseButItsCaptionIsNot(self) -> None:
        source = _DOCUMENTED.replace("The rows to count", "The gcp rows")
        violations = list(check_disfavored_gcp_term_in_docstrings(_PATH, source))
        assert [v.line for v in violations] == [18]

    @pytest.mark.parametrize(
        "comment",
        [
            "/** @internal */",
            "/** @type {import('x').Config} */",
            "/** @vitest-environment jsdom */",
            "/***/",
        ],
        ids=["marker", "type", "environment", "empty"],
    )
    def test_CommentWithoutProse_HasNoFindings(self, comment: str) -> None:
        source = f"{comment}\nexport const x = 1;\n"
        assert list(check_docstring_terminal_punctuation(_PATH, source)) == []


class TestJsdocRules:
    def test_ImperativeSummary_IsFlagged(self) -> None:
        source = "/** Return the count. */\n"
        assert len(list(check_imperative_docstring_opening(_PATH, source))) == 1

    @pytest.mark.parametrize(
        ("written", "expected"),
        [
            ("Reads one -- then stops.", "Reads one — then stops."),
            ("Reads one - then stops.", "Reads one — then stops."),
            ("Reads one — then stops.", "Reads one — then stops."),
        ],
        ids=["double_hyphen", "hyphen", "em_dash"],
    )
    def test_SentenceDash_BecomesASpacedEmDash(
        self, tmp_path: Path, written: str, expected: str
    ) -> None:
        path = tmp_path / "widget.ts"
        _ = path.write_text(f"/** {written} */\n", encoding="utf-8")
        _ = fix_path(path, frozenset({"RS054"}))
        assert path.read_text(encoding="utf-8") == f"/** {expected} */\n"

    @pytest.mark.parametrize(
        "prose",
        ["Calls /api/queues first.", "Wraps api() with a token."],
        ids=["url_path", "call"],
    )
    def test_AcronymInAPathOrCall_IsCode(self, prose: str) -> None:
        source = f"/** {prose} */\n"
        assert list(check_acronym_casing_in_docstrings(_PATH, source)) == []
