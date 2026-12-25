"""Segments JSDoc comments into the prose units the doc rules grade.

A JSDoc comment is Markdown behind a `*` gutter. Its first paragraph is the
summary, a blank line ends a paragraph, and a block tag (`@param`, `@returns`,
`@throws`, ...) opens a description that runs to the next tag or blank line.
Fenced code, tables, headings, and the body of a tag that holds no prose, such
as `@example`, yield nothing.
"""

import re
from collections.abc import Iterator, Mapping
from typing import NamedTuple

from repostyle._prose_text import LIST_ITEM_PATTERN, VERBATIM_LINE_PATTERN
from repostyle.languages import TypeScriptToken, lex_typescript
from repostyle.rules.prose._doc_comment_lines import (
    blanked_prose_lines,
    doc_comment_lines,
)
from repostyle.rules.prose._prose_sources import DocLine
from repostyle.rules.prose._prose_units import ProseUnit


class SegmentedJsdoc(NamedTuple):
    lineno: int
    """1-based line of the comment's opening `/**`."""
    col: int
    """1-based column of the comment's opening `/**`."""
    units: tuple[ProseUnit, ...]
    """The comment's summary, body, bullet, and `tag` units in order."""
    prose_lines: Mapping[int, str]
    """Each comment line, full width, with every non-prose column blanked."""


def jsdoc_comments(source: str) -> Iterator[SegmentedJsdoc]:
    """Yields each JSDoc comment in TypeScript `source`, segmented."""
    source_lines = source.splitlines()
    for token in lex_typescript(source):
        if token.kind == "doc_comment":
            yield _segment_jsdoc(token, source_lines)


def jsdoc_caption_end(text: str) -> int:
    """Returns the offset in a block-tag line where its description starts.

    The caption is the tag, any `{type}`, the name that `@param` and similar
    tags document, and the hyphen before the description.
    """
    match = _TAG_CAPTION_PATTERN.match(text)
    return match.end() if match is not None else 0


_TAG_CAPTION_PATTERN = re.compile(
    r"@(?:(?:param|property|prop|template|typeParam)\b(?:\s+\{(?!@)[^}]*\})?"
    + r"\s+(?:\[[^\]]*\]|\S+)|\w+(?:\s+\{(?!@)[^}]*\})?)(?:\s+-(?=\s|$))?\s*"
)


def _segment_jsdoc(token: TypeScriptToken, source_lines: list[str]) -> SegmentedJsdoc:
    """Builds the segmented record of one JSDoc `token`."""
    lines = doc_comment_lines(token, source_lines)
    segmenter = _JsdocSegmenter()
    for line in lines:
        segmenter.consume(line)
    segmenter.close()
    return SegmentedJsdoc(
        token.line,
        token.column + 1,
        tuple(segmenter.units),
        blanked_prose_lines(lines, source_lines, _INLINE_TAG_PATTERN),
    )


class _JsdocSegmenter:
    """Groups JSDoc lines into summary, body, bullet, and tag units.

    Feed lines in order with `consume`, call `close` after the last, then read
    `units`.
    """

    def __init__(self) -> None:
        self.units: list[ProseUnit] = []
        self._open: list[DocLine] = []
        self._open_kind = "summary"
        self._summary_done = False
        self._in_fence = False
        self._in_code_tag = False

    def close(self) -> None:
        """Finishes the open unit, appending it to `units`."""
        if not self._open:
            return
        self._summary_done = True
        text = _INLINE_TAG_PATTERN.sub(
            _inline_tag_text, " ".join(line.text for line in self._open)
        )
        last = self._open[-1]
        linenos = tuple(line.lineno for line in self._open)
        self.units.append(
            ProseUnit(self._open_kind, last.lineno, last.column + 1, text, linenos)
        )
        self._open = []

    def consume(self, line: DocLine) -> None:
        """Routes `line` to its unit, ending the open unit as needed."""
        text = line.text
        if text.startswith("```"):
            self.close()
            self._in_fence = not self._in_fence
        elif self._in_fence:
            return
        elif tag := _BLOCK_TAG_PATTERN.match(text):
            self.close()
            self._in_code_tag = tag.group(1) not in _PROSE_TAGS
            if not self._in_code_tag:
                self._start(line, "tag")
        elif self._in_code_tag:
            return
        elif not text or _is_verbatim(text):
            self.close()
        elif LIST_ITEM_PATTERN.match(text):
            self._start(line, "bullet")
        elif self._open:
            self._open.append(line)
        elif line.relative_indent < _CODE_INDENT:
            self._start(line, "body" if self._summary_done else "summary")

    def _start(self, line: DocLine, kind: str) -> None:
        """Closes the open unit and opens a `kind` unit at `line`."""
        self.close()
        self._open = [line]
        self._open_kind = kind


# Any other tag holds a name, a value, or code. A tag that is not listed is
# skipped, since a false finding on code costs more than missed prose.
_PROSE_TAGS = frozenset(
    {
        "deprecated",
        "description",
        "exception",
        "param",
        "privateRemarks",
        "prop",
        "property",
        "remarks",
        "return",
        "returns",
        "summary",
        "template",
        "throws",
        "todo",
        "typeParam",
        "yields",
    }
)

# Markdown reads a paragraph indented this far as code
_CODE_INDENT = 4

_BLOCK_TAG_PATTERN = re.compile(r"@([a-zA-Z]+)\b(?![/.])")


def _inline_tag_text(match: re.Match[str]) -> str:
    """Returns the prose an inline tag reads as: its label, or its target."""
    target, _, label = match.group(1).partition("|")
    return label.strip() or f"`{target.strip()}`"


def _is_verbatim(text: str) -> bool:
    """Reports whether a line is a Markdown heading, table row, or rule."""
    return text.startswith("#") or VERBATIM_LINE_PATTERN.match(text) is not None


_INLINE_TAG_PATTERN = re.compile(r"\{@\w+\s*([^{}]*)\}")
