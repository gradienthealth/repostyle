"""Segments Javadoc comments into the prose units the doc rules grade.

A Javadoc comment is HTML behind a `*` gutter. Its first paragraph is the
summary, a `<p>` opens a later paragraph, an `<li>` opens a bullet, and the
block tags (`@param`, `@return`, `@throws`, ...) close the description. An
inline tag that carries code -- `{@code x}`, `{@link Foo#bar}`, or a `<code>`
element -- reads as a backtick code span in a unit's text, so the prose helpers
that already skip backtick spans skip it too, and `<pre>` blocks hold no prose.
"""

import re
from collections.abc import Iterator, Mapping
from typing import NamedTuple

from repostyle.languages import JavaToken, lex_java
from repostyle.rules.prose._doc_comment_lines import (
    blanked_prose_lines,
    doc_comment_lines,
)
from repostyle.rules.prose._prose_sources import DocLine
from repostyle.rules.prose._prose_units import ProseUnit


class SegmentedJavadoc(NamedTuple):
    lineno: int
    """1-based line of the comment's opening `/**`."""
    col: int
    """1-based column of the comment's opening `/**`."""
    units: tuple[ProseUnit, ...]
    """The comment's summary, body, bullet, and `tag` units in order."""
    prose_lines: Mapping[int, str]
    """Each comment line, full width, with every non-prose column blanked."""
    text_ends: dict[int, int]
    """Each comment line's column just past its last non-blank character."""


def javadoc_comments(source: str) -> Iterator[SegmentedJavadoc]:
    """Yields each Javadoc comment in Java `source`, segmented into units."""
    source_lines = source.splitlines()
    for token in lex_java(source):
        if token.kind == "doc_comment":
            yield segment_javadoc(token, source_lines)


def tag_caption_end(text: str) -> int:
    """Returns the offset in a block-tag line where its description starts.

    The caption is the tag itself plus, for `@param`, `@throws`, and
    `@exception`, the name it documents, which is code rather than prose.
    """
    match = _TAG_CAPTION_PATTERN.match(text)
    return match.end() if match is not None else 0


_TAG_CAPTION_PATTERN = re.compile(r"@(?:param|throws|exception)\s+\S+|@\w+")


def segment_javadoc(token: JavaToken, source_lines: list[str]) -> SegmentedJavadoc:
    """Builds the segmented record of one Javadoc `token`."""
    lines = doc_comment_lines(token, source_lines)
    segmenter = _JavadocSegmenter()
    for line in lines:
        segmenter.consume(line)
    segmenter.close()
    return SegmentedJavadoc(
        token.line,
        token.column + 1,
        tuple(segmenter.units),
        blanked_prose_lines(lines, source_lines, _MARKUP_PATTERN),
        {line.lineno: line.column + len(line.text) for line in lines},
    )


class _JavadocSegmenter:
    """Groups Javadoc lines into summary, body, bullet, and tag units.

    Feed lines in order with `consume`, call `close` after the last, then read
    `units`. A blank line or `<p>` ends a paragraph, an `<li>`, `<dt>`, or
    `<dd>` opens a bullet that later lines extend until the next item or list
    end, a `<pre>` block, table, or heading yields nothing, and a block tag
    opens a `tag` unit that every following line extends until the next tag,
    since block tags end the description.
    """

    def __init__(self) -> None:
        self.units: list[ProseUnit] = []
        self._open: list[DocLine] = []
        self._open_kind = "summary"
        self._summary_done = False
        self._closing_tag = ""
        self._in_tags = False

    def close(self) -> None:
        """Finishes the open unit, appending it to `units` if it has prose."""
        if not self._open:
            return
        kind = self._open_kind
        if kind == "summary":
            self._summary_done = True
        text = _unit_text(" ".join(line.text for line in self._open))
        last = self._open[-1]
        linenos = tuple(line.lineno for line in self._open)
        self._open = []
        if text:
            self.units.append(
                ProseUnit(kind, last.lineno, last.column + 1, text, linenos)
            )

    def consume(self, line: DocLine) -> None:
        """Routes `line` to its unit, ending the open unit as needed."""
        text = line.text
        if self._consume_verbatim(text):
            return
        if _BLOCK_TAG_PATTERN.match(text):
            self._in_tags = True
            self._start(line, "tag")
        elif self._in_tags:
            self._extend(line)
        elif not text or _LIST_BOUNDARY_PATTERN.match(text):
            self.close()
        elif text.startswith(_ITEM_OPENERS):
            self._start(line, "bullet")
        elif text.startswith("<p>"):
            self._start(line, "body")
        elif self._open:
            self._open.append(line)
        else:
            self._start(line, "body" if self._summary_done else "summary")

    def _consume_verbatim(self, text: str) -> bool:
        """Tracks a block holding no prose, reporting whether `text` is in one.

        A `<pre>` block holds code, a `<table>` holds cells rather than
        sentences, and a heading is a label; each runs to its closing tag.
        """
        if self._closing_tag:
            if self._closing_tag in text.lower():
                self._closing_tag = ""
            return True
        match = _VERBATIM_OPENER_PATTERN.match(text)
        if match is None:
            return False
        self.close()
        closing = f"</{match.group(1).lower()}>"
        if closing not in text.lower():
            self._closing_tag = closing
        return True

    def _extend(self, line: DocLine) -> None:
        """Adds a non-blank `line` to the open tag unit."""
        if line.text:
            self._open.append(line)

    def _start(self, line: DocLine, kind: str) -> None:
        """Closes the open unit and opens a `kind` unit at `line`."""
        self.close()
        self._open = [line]
        self._open_kind = kind


_BLOCK_TAG_PATTERN = re.compile(r"@[a-zA-Z]+\b")


_VERBATIM_OPENER_PATTERN = re.compile(r"<(pre|table|h[1-6])\b", re.IGNORECASE)


_ITEM_OPENERS = ("<li>", "<dt>", "<dd>")


_LIST_BOUNDARY_PATTERN = re.compile(r"</?(?:ul|ol|dl|blockquote)>\s*$")


def _unit_text(text: str) -> str:
    """Rewrites Javadoc markup in `text` into plain prose with code spans.

    A code-carrying inline tag or `<code>` element becomes a backtick span of
    its content, any other inline tag keeps its content as prose, an HTML tag
    drops, and an entity becomes the character it names.
    """
    text = _CODE_ELEMENT_PATTERN.sub(lambda match: f"`{match.group(1)}`", text)
    text = _INLINE_TAG_CONTENT_PATTERN.sub(_inline_tag_text, text)
    text = _HTML_TAG_PATTERN.sub("", text)
    for entity, character in _ENTITIES.items():
        text = text.replace(entity, character)
    return " ".join(text.split())


def _inline_tag_text(match: re.Match[str]) -> str:
    """Returns the prose an inline tag reads as."""
    tag, content = match.group(1), match.group(2).strip()
    if tag in _CODE_TAGS:
        return f"`{content}`"
    return content


_CODE_TAGS = frozenset({"code", "link", "linkplain", "literal", "value"})


_CODE_ELEMENT_PATTERN = re.compile(r"<code>(.*?)</code>")


_INLINE_TAG_CONTENT_PATTERN = re.compile(r"\{@(\w+)((?:[^{}]|\{[^{}]*\})*)\}")


_HTML_TAG_PATTERN = re.compile(r"</?[A-Za-z][^>]*>")


_ENTITIES = {"&lt;": "<", "&gt;": ">", "&amp;": "&", "&mdash;": "—", "&nbsp;": " "}


_MARKUP_PATTERN = re.compile(
    r"\{@\w+(?:[^{}]|\{[^{}]*\})*\}|<code>.*?</code>|</?[A-Za-z][^>]*>|&[#\w]+;",
    re.DOTALL,
)
