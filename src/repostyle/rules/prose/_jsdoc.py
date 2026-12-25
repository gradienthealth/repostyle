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
    """Each comment line, full width, with every non-prose column blanked.

    The blanked columns include a block tag's caption.
    """


def jsdoc_comments(source: str, *, has_jsx: bool) -> Iterator[SegmentedJsdoc]:
    """Yields each JSDoc comment in TypeScript `source`, segmented."""
    source_lines = source.split("\n")
    for token in lex_typescript(source, has_jsx=has_jsx):
        if token.kind == "doc_comment":
            yield _segment_jsdoc(token, source_lines)


def _segment_jsdoc(token: TypeScriptToken, source_lines: list[str]) -> SegmentedJsdoc:
    """Builds the segmented record of one JSDoc `token`."""
    lines = doc_comment_lines(token, source_lines)
    segmenter = _JsdocSegmenter()
    for line in lines:
        segmenter.consume(line)
    segmenter.close()
    prose_lines = dict(blanked_prose_lines(lines, source_lines, _INLINE_TAG_PATTERN))
    for lineno, end in segmenter.caption_ends.items():
        prose_lines[lineno] = " " * end + prose_lines[lineno][end:]
    return SegmentedJsdoc(
        token.line, token.column + 1, tuple(segmenter.units), prose_lines
    )


class _JsdocSegmenter:
    """Groups JSDoc lines into summary, body, bullet, and tag units.

    Feed lines in order with `consume`, call `close` after the last, then read
    `units` and `caption_ends`, the column on each block-tag line where the
    tag's description starts.
    """

    def __init__(self) -> None:
        self.units: list[ProseUnit] = []
        self.caption_ends: dict[int, int] = {}
        self._open: list[DocLine] = []
        self._open_kind = "summary"
        self._summary_done = False
        self._fence = ""
        self._skips_to_blank = False
        self._in_code_tag = False

    def close(self) -> None:
        """Finishes the open unit, appending it to `units` if it has prose."""
        if not self._open:
            return
        self._summary_done = True
        text = " ".join(line.text for line in self._open)
        if self._open[0].lineno in self.caption_ends:
            text = text[_caption_end(text) :]
        last = self._open[-1]
        linenos = tuple(line.lineno for line in self._open)
        self._open = []
        if text:
            text = _INLINE_TAG_PATTERN.sub(_inline_tag_text, text)
            self.units.append(
                ProseUnit(self._open_kind, last.lineno, last.column + 1, text, linenos)
            )

    def consume(self, line: DocLine) -> None:
        """Routes `line` to its unit, ending the open unit as needed."""
        text = line.text
        if self._consume_verbatim(text):
            return
        if tag := _BLOCK_TAG_PATTERN.match(text):
            self._start_tag(line, tag.group(1))
        elif self._in_code_tag:
            return
        elif LIST_ITEM_PATTERN.match(text):
            self._start(line, "bullet")
        elif self._open:
            self._open.append(line)
        elif line.relative_indent < _CODE_INDENT:
            self._start(line, self._paragraph_kind())

    def _consume_verbatim(self, text: str) -> bool:
        """Tracks lines that hold no prose, reporting whether `text` is one.

        A fence closes on its own character, so one kind can quote the other. A
        table row can look like prose until the delimiter row beneath it, which
        then discards the open unit.
        """
        fence = _FENCE_PATTERN.match(text)
        if self._fence:
            if fence is not None and fence.group().startswith(self._fence):
                self._fence = ""
            return True
        if fence is not None:
            self.close()
            self._fence = fence.group()
            return True
        if _TABLE_DELIMITER_PATTERN.match(text):
            self._open = []
            self._skips_to_blank = True
        if not text or text.startswith("#") or VERBATIM_LINE_PATTERN.match(text):
            self.close()
            self._skips_to_blank = self._skips_to_blank and bool(text)
            return True
        return self._skips_to_blank

    def _paragraph_kind(self) -> str:
        """Returns the kind of a paragraph opening here."""
        return "body" if self._summary_done else "summary"

    def _start(self, line: DocLine, kind: str) -> None:
        """Closes the open unit and opens a `kind` unit at `line`."""
        self.close()
        self._open = [line]
        self._open_kind = kind

    def _start_tag(self, line: DocLine, tag: str) -> None:
        """Closes the open unit and opens the block tag at `line`."""
        self.close()
        self._in_code_tag = tag not in _PROSE_TAGS and tag not in _PARAGRAPH_TAGS
        if self._in_code_tag:
            return
        self.caption_ends[line.lineno] = line.column + _caption_end(line.text)
        self._start(line, self._paragraph_kind() if tag in _PARAGRAPH_TAGS else "tag")


_FENCE_PATTERN = re.compile(r"`{3,}|~{3,}")

_TABLE_DELIMITER_PATTERN = re.compile(r"^\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?$")


# Any other tag holds a name, a value, or code. A tag that is not listed is
# skipped, since a false finding on code costs more than missed prose.
_PROSE_TAGS = frozenset(
    {
        "deprecated",
        "exception",
        "param",
        "privateRemarks",
        "prop",
        "property",
        "remarks",
        "return",
        "returns",
        "template",
        "throws",
        "todo",
        "typeParam",
        "yields",
    }
)

# A tag whose text is a paragraph of the comment itself
_PARAGRAPH_TAGS = frozenset({"description", "summary"})

# Markdown reads a paragraph indented this far as code
_CODE_INDENT = 4

_BLOCK_TAG_PATTERN = re.compile(r"@([a-zA-Z]+)\b(?![/.])")


def _caption_end(text: str) -> int:
    """Returns the offset in a block-tag line where its description starts.

    The caption is the tag, any `{type}`, the name that `@param` and similar
    tags document, and the hyphen before the description.
    """
    match = _TAG_CAPTION_PATTERN.match(text)
    return match.end() if match is not None else 0


# A type nests braces, as `{{x: number}}` does. One that does not close on its
# own line takes the rest of the line.
_TYPE = r"(?:\s+(?:\{(?!@)(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}|\{(?!@)[^}]*$))?"

_TAG_CAPTION_PATTERN = re.compile(
    rf"@(?:(?:param|property|prop|template|typeParam)\b{_TYPE}"
    + rf"(?:\s+(?:\[[^\]]*\]|\S+))?|\w+{_TYPE})(?:\s+-(?=\s|$))?\s*"
)


def _inline_tag_text(match: re.Match[str]) -> str:
    """Returns the prose an inline tag reads as: its label, or its target."""
    target, _, label = match.group(1).partition("|")
    return label.strip() or f"`{target.strip()}`"


_INLINE_TAG_PATTERN = re.compile(r"\{@\w+\s*([^{}]*)\}")
