"""The documentation blocks of a source file, read the same in every language.

A doc block is one unit's documentation: a Python docstring, a Java Javadoc
comment, or a TypeScript JSDoc comment. A prose rule that grades only what the
documentation says -- its mood, its punctuation, its spelling of a product name
-- reads these blocks instead of walking a language's syntax, so it reaches
every language that contributes them. A rule that needs the documented code
itself, such as the parameters an `Args:` section must name, still reads that
language's syntax.
"""

import ast
from collections.abc import Callable, Iterator
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from repostyle._python_source import parse_python
from repostyle.languages import JAVA, PYTHON, TYPESCRIPT, language_for
from repostyle.rules.prose._docstring_edits import blank_outside_docstring
from repostyle.rules.prose._docstring_source import (
    docstring_constant,
    docstring_prose_units,
    docstring_summary_line,
)
from repostyle.rules.prose._javadoc import (
    SegmentedJavadoc,
    javadoc_comments,
    tag_caption_end,
)
from repostyle.rules.prose._jsdoc import (
    SegmentedJsdoc,
    jsdoc_caption_end,
    jsdoc_comments,
)
from repostyle.rules.prose._prose_analysis import ENTRY_CAPTION_PATTERN
from repostyle.rules.prose._prose_sources import walk_docstring_owners
from repostyle.rules.prose._prose_units import ProseUnit


class DocBlock(NamedTuple):
    lineno: int
    """1-based line a finding about the whole block points at."""
    col: int
    """1-based column a finding about the whole block points at."""
    summary: str
    """The block's opening line of prose, markup resolved to plain text."""
    units: tuple[ProseUnit, ...]
    """The block's summary, body, entry, bullet, and `tag` units in order."""
    scan_lines: tuple[tuple[int, str], ...]
    """Each prose line, full width, with code and captions blanked."""
    is_comment: bool
    """Whether the block is a `/** */` comment, not a Python docstring."""


@lru_cache(maxsize=128)
def doc_blocks(path: Path, source: str) -> tuple[DocBlock, ...]:
    """Returns every documentation block in `source`, by its file's language.

    A Python file contributes the docstring of each module, class, and
    function, anchored on its owner; a Java or TypeScript file contributes each
    `/** */` comment, anchored on its opening `/**`. Every other file, and a
    Python file that does not parse, contributes none.
    """
    language = language_for(path)
    if language is PYTHON:
        return tuple(_python_blocks(path, source))
    if language is JAVA:
        return tuple(
            _comment_block(doc, tag_caption_end) for doc in javadoc_comments(source)
        )
    if language is TYPESCRIPT:
        return tuple(
            _comment_block(doc, jsdoc_caption_end) for doc in jsdoc_comments(source)
        )
    return ()


def _python_blocks(path: Path, source: str) -> Iterator[DocBlock]:
    """Yields the docstring block of each owner in a Python `source`."""
    tree = parse_python(path, source)
    if tree is None:
        return
    source_lines = source.splitlines()
    for node in walk_docstring_owners(tree):
        constant = docstring_constant(node)
        docstring = ast.get_docstring(node, clean=True)
        if constant is None or docstring is None:
            continue
        units = tuple(docstring_prose_units(constant))
        yield DocBlock(
            getattr(node, "lineno", 1),
            getattr(node, "col_offset", 0) + 1,
            docstring_summary_line(docstring),
            units,
            tuple(_python_scan_lines(units, constant, source_lines)),
            is_comment=False,
        )


def _python_scan_lines(
    units: tuple[ProseUnit, ...],
    constant: ast.Constant,
    source_lines: list[str],
) -> Iterator[tuple[int, str]]:
    """Yields each docstring prose line confined to the literal's columns.

    A one-line `def` or `class` signature and a trailing comment sharing a line
    are blanked, and so is an entry unit's leading `name:` caption, since a
    parameter name is code the author spells rather than prose.
    """
    prose_lines = sorted({lineno for unit in units for lineno in unit.linenos})
    caption_lines = {unit.linenos[0] for unit in units if unit.kind == "entry"}
    for lineno in prose_lines:
        line = blank_outside_docstring(source_lines[lineno - 1], lineno, constant)
        yield lineno, _blank_entry_caption(line) if lineno in caption_lines else line


def _blank_entry_caption(line: str) -> str:
    """Blanks an entry line's leading `name:` caption to equal-length spaces.

    The blanking preserves every following character's offset, so a token found
    past the caption still indexes the original `line`. A line carrying no
    caption is returned unchanged.
    """
    stripped = line.lstrip()
    match = ENTRY_CAPTION_PATTERN.match(stripped)
    if match is None:
        return line
    indent = len(line) - len(stripped)
    end = indent + match.end()
    return line[:indent] + " " * (end - indent) + line[end:]


def _comment_block(
    doc: SegmentedJavadoc | SegmentedJsdoc, caption_end: _CaptionEnd
) -> DocBlock:
    """Builds the doc block of one segmented `/** */` comment."""
    summary = next((unit.text for unit in doc.units if unit.kind == "summary"), "")
    return DocBlock(
        doc.lineno,
        doc.col,
        summary,
        doc.units,
        tuple(_comment_scan_lines(doc, caption_end)),
        is_comment=True,
    )


# Finds the offset in a block-tag line where the tag's description starts
_CaptionEnd = Callable[[str], int]


def _comment_scan_lines(
    doc: SegmentedJavadoc | SegmentedJsdoc, caption_end: _CaptionEnd
) -> Iterator[tuple[int, str]]:
    """Yields each comment prose line with its block-tag caption blanked."""
    caption_lines = {unit.linenos[0] for unit in doc.units if unit.kind == "tag"}
    prose_lines = sorted({lineno for unit in doc.units for lineno in unit.linenos})
    for lineno in prose_lines:
        line = doc.prose_lines[lineno]
        if lineno in caption_lines:
            start = len(line) - len(line.lstrip())
            end = start + caption_end(line[start:])
            line = line[:start] + " " * (end - start) + line[end:]
        yield lineno, line
