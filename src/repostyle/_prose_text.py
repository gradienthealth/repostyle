"""Reads sentences, line shapes, code spans, and dashes in prose text."""

import re
from collections.abc import Iterator
from typing import Final

_SENTENCE_BOUNDARY_PATTERN = re.compile(r"[.!?][)\"']*\s+[A-Z]")

_INITIALISM_PATTERN = re.compile(r"(?:[A-Za-z]\.)+|\d+\.")

_SENTENCE_ABBREVIATIONS = frozenset(
    {"etc.", "vs.", "cf.", "al.", "Dr.", "Mr.", "Mrs.", "Ms.", "St.", "Inc.", "Ltd."}
)

LIST_ITEM_PATTERN: Final = re.compile(r"^(?:[-*+]|\d+[.)]) ")

VERBATIM_LINE_PATTERN: Final = re.compile(r"^\||^[-+=][-+=|\s]*$")

SECTION_ENTRY_PATTERN: Final = re.compile(r"^\S+:(\s|$)")

_TEMPORAL_MARKER_PATTERN = re.compile(
    r"\b(previously|used to|formerly|originally|as discussed|we decided"
    + r"|for now|changed to|switched to)\b",
    re.IGNORECASE,
)

BACKTICK_SPAN_PATTERN: Final = re.compile(r"`[^`]*`")

URI_PATTERN: Final = re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://\S+")

STANDARD_SENTENCE_DASH: Final = " -- "

_UNAMBIGUOUS_DASH_PATTERNS = (
    re.compile(r" ?— ?"),
    re.compile(r" – "),  # noqa: RUF001
)

_HYPHEN_DASH_PATTERNS = (
    re.compile(r"(?<=[A-Za-z]) - (?=[A-Za-z])"),
    re.compile(r"(?<=[A-Za-z])(?:--|-- )(?=[A-Za-z])"),
)


def has_sentence_boundary(text: str) -> bool:
    """Reports whether `text` runs more than one sentence.

    A terminal mark followed by whitespace and a capital opens a second
    sentence, unless the token ending in the mark is an initialism, a decimal,
    or a known abbreviation, which carry an internal period without closing a
    sentence.
    """
    for match in _SENTENCE_BOUNDARY_PATTERN.finditer(text):
        token = text[: match.start() + 1].split()[-1]
        if token.lower() in _SENTENCE_ABBREVIATIONS:
            continue
        if _INITIALISM_PATTERN.fullmatch(token):
            continue
        return True
    return False


def nonstandard_dashes_in_prose(text: str) -> Iterator[tuple[int, str, str]]:
    """Yields each nonstandard sentence dash in a run of prose text.

    Reports a `(offset, found, replacement)` triple for every em dash, spaced
    en dash, letter-flanked spaced hyphen, or mis-spaced double hyphen doing
    sentence work in `text`, where `offset` is the match's 0-based position,
    `found` is the text as written, and `replacement` is always
    `STANDARD_SENTENCE_DASH`. Backtick code spans and URIs are blanked to
    equal-length whitespace first, so a dash in code font (`git log -- path`)
    or inside a URL is left alone and the offsets still index the original
    `text`; a dash beside such a span is still caught, since its line-edge test
    reads the original text. An em or en dash with nothing else on its line
    before or after it -- the wrap point of a reflowed paragraph -- is skipped,
    so a rewrite never leaves stray whitespace at a line edge. A replacement
    changes length, so a caller rewriting in place applies the triples in
    reverse offset order. Shared by RS054's docstring and comment checks.
    """
    masked = blank_prose_spans(text)
    matches = [
        (match.start(), match.group())
        for pattern in _UNAMBIGUOUS_DASH_PATTERNS
        for match in pattern.finditer(masked)
        if text[: match.start()].strip() and text[match.end() :].strip()
    ]
    matches.extend(
        (match.start(), match.group())
        for pattern in _HYPHEN_DASH_PATTERNS
        for match in pattern.finditer(masked)
    )
    for offset, found in sorted(matches):
        yield offset, found, STANDARD_SENTENCE_DASH


def blank_prose_spans(text: str) -> str:
    """Replaces each backtick span and URI in `text` with equal-length spaces.

    Keeping the run's length preserves every other character's offset, so a
    token position found in the blanked text indexes the original `text`.
    """
    without_spans = BACKTICK_SPAN_PATTERN.sub(
        lambda match: " " * len(match.group()), text
    )
    return URI_PATTERN.sub(lambda match: " " * len(match.group()), without_spans)


def temporal_markers(text: str) -> tuple[str, ...]:
    """Lists the distinct RS045 markers a prose unit narrates with.

    Backtick spans are masked first, so a marker quoted as a referenced token
    does not count; only a bare narrative occurrence does. Each marker is
    lowercased and listed once, in first-mention order, so one prose unit
    yields at most one finding per distinct marker.
    """
    bare = BACKTICK_SPAN_PATTERN.sub(" ", text)
    seen: list[str] = []
    for match in _TEMPORAL_MARKER_PATTERN.finditer(bare):
        marker = match.group(1).lower()
        if marker not in seen:
            seen.append(marker)
    return tuple(seen)
