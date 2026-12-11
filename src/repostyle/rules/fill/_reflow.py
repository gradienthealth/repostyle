"""Checks and reflows documentation paragraphs."""

from __future__ import annotations

import itertools
import re
from collections.abc import Iterator
from typing import Final

from repostyle.rules._violation import (
    RS_DOC_FILL,
    Violation,
)
from repostyle.rules.fill._display_width import (
    FillLine,
    atomic_tokens,
    display_width,
    expand_tabs,
    hanging_indent,
    holds_triple_quote,
    span_crosses_line,
)

CANONICAL_SECTION_HEADERS: Final = frozenset(
    {
        "Args:",
        "Attributes:",
        "Example:",
        "Examples:",
        "Note:",
        "Notes:",
        "Raises:",
        "Returns:",
        "Yields:",
    }
)

PREFORMATTED_LINE_PATTERN: Final = re.compile("\\\\$|\\S {3,}\\S")


def unit_violations(unit: list[FillLine], columns: int) -> Iterator[Violation]:
    """Yields wrapping faults found in one prose unit filled to `columns`."""
    for line, following in itertools.pairwise(unit):
        first_word = atomic_tokens(following.text)[0]
        if display_width(f"{line.rendered} {first_word}") <= columns:
            yield Violation(
                line.lineno,
                line.indent + 1,
                RS_DOC_FILL,
                f"under-wrapped line: '{first_word}' still fits within {columns} columns",
            )
    for line in unit:
        if display_width(line.rendered) <= columns or "://" in line.rendered:
            continue
        if not _has_break_before_limit(line, columns):
            continue
        yield Violation(
            line.lineno,
            line.indent + 1,
            RS_DOC_FILL,
            f"line exceeds {columns} columns; rewrap the paragraph",
        )


def _has_break_before_limit(line: FillLine, columns: int) -> bool:
    """Reports whether a legal wrap break falls within the column limit.

    A space inside a backtick `...` span is not a legal break, as with a URL,
    so a line may pass the limit without one. Backticks that do not pair up
    cannot delimit a span, so every space then counts. The line is scanned with
    its tabs expanded, so an index is a column and the break has to fall within
    the limit as a reader sees it.
    """
    expanded = expand_tabs(line.rendered)
    prefix_width = display_width(line.rendered[: len(line.rendered) - len(line.text)])
    backticks_paired = line.rendered.count("`") % 2 == 0
    in_span = False
    for index, char in enumerate(expanded[: columns + 1]):
        if char == "`" and backticks_paired:
            in_span = not in_span
        elif char == " " and (not in_span) and (index > prefix_width):
            return True
    return False


def reflow_unit(unit: list[FillLine], columns: int) -> tuple[str, ...] | None:
    """Returns `unit` rewrapped to `columns`, or `None` to skip it.

    A unit whose text contains a triple quote is skipped, since rewrapping
    would move the quote, and one with a backtick span hard-wrapped across
    source lines is skipped too, since rejoining it would have to invent the
    whitespace the break elided. `check_doc_fill` exempts both, so this returns
    `None` only for a unit it raised nothing about. The first line keeps the
    unit's leading whitespace and any marker; continuation lines wrap to the
    hanging indent. Both are emitted with the unit's own indent characters,
    tabs included, but measured at their expanded width, so no returned line
    runs past the limit as a reader sees it.
    """
    if holds_triple_quote(unit) or span_crosses_line(unit):
        return None
    first_indent = unit[0].indent
    lead = unit[0].rendered[:first_indent]
    cont = lead + " " * (hanging_indent(unit) - first_indent)
    words = atomic_tokens(" ".join(line.text for line in unit))
    lines: list[str] = []
    current = lead + words[0]
    for word in words[1:]:
        extended = f"{current} {word}"
        if display_width(extended) <= columns:
            current = extended
        else:
            lines.append(current)
            current = cont + word
    lines.append(current)
    return tuple(lines)


DOC_FILL_COLUMNS: Final = 79
