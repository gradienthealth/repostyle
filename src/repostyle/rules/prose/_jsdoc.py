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
    source_lines = source.split("\n")
    for token in lex_typescript(source, has_jsx=has_jsx):
        if token.kind == "doc_comment":
            yield _segment_jsdoc(token, source_lines)


def _segment_jsdoc(token: TypeScriptToken, source_lines: list[str]) -> SegmentedJsdoc:
    lines = doc_comment_lines(token, source_lines)
    segmenter = _JsdocSegmenter()
    for line in lines:
        segmenter.consume(line)
    segmenter.close()
    prose_lines = dict(blanked_prose_lines(lines, source_lines, _CODE_PATTERN))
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
        self._opens_with_tag = False
        self._summary_done = False
        self._fence = ""
        self._in_table = False
        self._in_code_tag = False

    def close(self) -> None:
        """Finishes the open unit, appending it to `units` if it has prose."""
        if not self._open:
            return
        self._summary_done = True
        text = " ".join(line.text for line in self._open)
        if self._opens_with_tag:
            end = _caption_end(text)
            self._record_caption(end)
            text = text[end:]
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
        if self._consume_fence(text):
            return
        if tag := _BLOCK_TAG_PATTERN.match(text):
            self._start_tag(line, tag.group(1))
        elif self._in_code_tag or self._consume_verbatim(text):
            return
        elif LIST_ITEM_PATTERN.match(text):
            self._start(line, "bullet")
        elif self._open:
            self._open.append(line)
        elif line.relative_indent < _CODE_INDENT:
            self._start(line, self._paragraph_kind())

    def _consume_fence(self, text: str) -> bool:
        """Tracks fenced code, reporting whether `text` is fenced or a fence.

        A fence closes on a bare run of its own character at least as long.
        """
        if self._fence:
            if text.startswith(self._fence) and not text.strip(self._fence[0]):
                self._fence = ""
            return True
        fence = _FENCE_PATTERN.match(text)
        if fence is None:
            return False
        self.close()
        self._fence = fence.group()
        return True

    def _consume_verbatim(self, text: str) -> bool:
        """Tracks tables, reporting whether `text` is blank or holds no prose.

        A table's header row reads as prose until the delimiter row beneath it,
        which takes it back out of the open unit.
        """
        if _TABLE_DELIMITER_PATTERN.match(text):
            _ = self._open.pop() if self._open else None
            self._in_table = True
        self._in_table = self._in_table and bool(text)
        is_verbatim = (
            not text
            or text.startswith("#")
            or VERBATIM_LINE_PATTERN.match(text) is not None
        )
        if is_verbatim or self._in_table:
            self.close()
        return is_verbatim or self._in_table

    def _paragraph_kind(self) -> str:
        return "body" if self._summary_done else "summary"

    def _record_caption(self, length: int) -> None:
        """Records where the caption ends on each open line it covers."""
        for line in self._open:
            if length <= 0:
                return
            self.caption_ends[line.lineno] = line.column + min(length, len(line.text))
            length -= len(line.text) + 1

    def _start(self, line: DocLine, kind: str) -> None:
        self.close()
        self._open = [line]
        self._open_kind = kind
        self._opens_with_tag = False

    def _start_tag(self, line: DocLine, tag: str) -> None:
        self.close()
        self._in_table = False
        self._in_code_tag = tag not in _PROSE_TAGS and tag not in _PARAGRAPH_TAGS
        if self._in_code_tag:
            return
        self._start(line, self._paragraph_kind() if tag in _PARAGRAPH_TAGS else "tag")
        self._opens_with_tag = True


_FENCE_PATTERN = re.compile(r"`{3,}|~{3,}")

_TABLE_DELIMITER_PATTERN = re.compile(r"^\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?$")


# An unlisted tag is skipped, since its body may be a name, a value, or code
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

_PARAGRAPH_TAGS = frozenset({"description", "summary"})

# Markdown reads a paragraph indented this far as code
_CODE_INDENT = 4

_BLOCK_TAG_PATTERN = re.compile(r"@([a-zA-Z]+)\b(?![/.])")


def _caption_end(text: str) -> int:
    """Returns the offset in a block tag's text where its description starts.

    The caption is the tag, any `{type}`, the name that `@param` and similar
    tags document, and the hyphen before the description.
    """
    tag = _BLOCK_TAG_PATTERN.match(text)
    if tag is None:
        return 0
    end = _type_end(text, tag.end())
    if tag.group(1) in _NAMED_TAGS and (name := _TAG_NAME_PATTERN.match(text, end)):
        end = name.end()
    hyphen = _TAG_HYPHEN_PATTERN.match(text, end)
    return end if hyphen is None else hyphen.end()


def _type_end(text: str, start: int) -> int:
    """Returns the end of the `{type}` after `start`, or `start` without one.

    A type nests braces, as `{{x: number}}` does. One that never closes takes
    the rest of the text, so none of it reads as prose.
    """
    opening = _TYPE_OPENING_PATTERN.match(text, start)
    if opening is None:
        return start
    depth = 0
    for brace in re.finditer("[{}]", text[start:]):
        depth += 1 if brace.group() == "{" else -1
        if depth == 0:
            return start + brace.end()
    return len(text)


_NAMED_TAGS = frozenset({"param", "prop", "property", "template", "typeParam"})

_TYPE_OPENING_PATTERN = re.compile(r"\s+\{(?!@)")

_TAG_NAME_PATTERN = re.compile(r"\s+(?:\[[^\]]*\]|[^\s,]+(?:,\s*[^\s,]+)*)")

_TAG_HYPHEN_PATTERN = re.compile(r"(?:\s+-(?=\s|$))?\s*")


def _inline_tag_text(match: re.Match[str]) -> str:
    """Returns the prose an inline tag reads as: its label, or its target."""
    target, _, label = match.group(1).partition("|")
    return label.strip() or f"`{target.strip()}`"


_INLINE_TAG_PATTERN = re.compile(r"\{@\w+\s*([^{}]*)\}")

# An inline tag, or a code span closed by as many backticks as opened it. A
# span can wrap onto the next line but not across a blank one.
_CODE_PATTERN = re.compile(
    r"\{@\w+\s*[^{}]*\}|(?<!`)(`+)(?!`)(?:(?!\n\s*\n).)+?(?<!`)\1(?!`)", re.DOTALL
)
