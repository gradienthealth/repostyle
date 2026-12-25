"""TypeScript documentation rules: JSDoc tags and comments above an export."""

import re
from collections.abc import Iterator
from pathlib import Path

from repostyle._comment_prose import is_prose_comment, standalone_comment_blocks
from repostyle._punctuation import terminal_punctuation_fault
from repostyle.languages import comment_text
from repostyle.rules._violation import (
    RS_LOWERCASE_ENTRY_DESCRIPTION,
    RS_SUMMARY_COMMENT_AS_DOCSTRING,
    RS_TERMINAL_PUNCTUATION,
    Violation,
)
from repostyle.rules.prose import (
    ProseUnit,
    doc_blocks,
    opens_with_lowercase_prose,
)


def check_jsdoc_tag_punctuation(path: Path, source: str) -> Iterator[Violation]:
    """A JSDoc block-tag description ends with terminal punctuation.

    A description that ends in a colon or a URL is exempt.
    """
    for unit in _tag_units(path, source):
        if terminal_punctuation_fault(unit.text, is_prose=True) is not None:
            yield Violation(
                unit.lineno,
                unit.col,
                RS_TERMINAL_PUNCTUATION,
                "a block-tag description must end with '.', '!', or '?'",
            )


def check_jsdoc_tag_casing(path: Path, source: str) -> Iterator[Violation]:
    """A JSDoc block-tag description opens with a capital letter.

    A description that opens with a code span, a code name such as `rowCount`,
    or a literal such as `true` is exempt.
    """
    source_lines = source.split("\n")
    for unit in _tag_units(path, source):
        is_literal = _LITERAL_PATTERN.match(unit.text) is not None
        if opens_with_lowercase_prose(unit.text) and not is_literal:
            lineno = unit.linenos[0]
            yield Violation(
                lineno,
                source_lines[lineno - 1].find("@") + 1,
                RS_LOWERCASE_ENTRY_DESCRIPTION,
                "a block-tag description opens in lowercase; begin it with a "
                + "capital letter",
            )


_LITERAL_PATTERN = re.compile(r"(?:true|false|null|undefined)\b")


def check_typescript_export_comment(path: Path, source: str) -> Iterator[Violation]:
    """A `//` comment that documents an export is written as `/** */`.

    Fires on a comment directly above an unindented export when its first line
    is prose: a capital and at least three words. A copyright or license notice
    and an export list or re-export (`export { a }`, `export * from`) are
    exempt.
    """
    source_lines = source.split("\n")
    for block in standalone_comment_blocks(path, source):
        lineno, column, string = block[0]
        following = block[-1][0]
        if following >= len(source_lines):
            continue
        if _EXPORT_PATTERN.match(source_lines[following]) is None:
            continue
        is_notice = any(_NOTICE_PATTERN.search(line) for _, _, line in block)
        if is_prose_comment(comment_text(string)) and not is_notice:
            yield Violation(
                lineno,
                column + 1,
                RS_SUMMARY_COMMENT_AS_DOCSTRING,
                "a comment that documents an export should be `/** */`, which "
                + "editors show where it is used",
            )


_EXPORT_PATTERN = re.compile(r"export\s+(?:type\s+\w|(?!type\b)[a-z])")


_NOTICE_PATTERN = re.compile(r"\b(?:Copyright|Licensed|SPDX)\b")


def _tag_units(path: Path, source: str) -> Iterator[ProseUnit]:
    for block in doc_blocks(path, source):
        for unit in block.units:
            if unit.kind == "tag":
                yield unit
