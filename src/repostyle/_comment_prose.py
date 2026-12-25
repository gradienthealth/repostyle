"""Classifies comments as tool directives, commented-out code, or prose."""

import ast
import re
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Final

from repostyle.languages import comment_text, extract_comments

DIRECTIVE_COMMENT_PATTERN: Final = re.compile(
    r"^[ \t]*(!|type:|style:|noqa\b|nosec\b|pragma\b|pylint:|mypy:|pyright:"
    + r"|ruff:|isort:|fmt:|codespell:|noinspection\b|CHECKSTYLE:|@formatter:"
    + r"|spotless:|NOPMD\b|NOSONAR\b|@ts-|<reference\b|(?:eslint|oxlint|biome)-"
    + r"|prettier-ignore\b|(?:v8|c8|istanbul) ignore\b|@vitest-environment\b"
    + r"|#(?:end)?region\b|sourceMappingURL=)",
)

_CODING_DECLARATION_PATTERN = re.compile(r"coding[:=]\s*[-\w.]+")

PositionedComment = tuple[int, int, str]


def is_prose_comment(text: str) -> bool:
    """Reports whether a comment's text reads as a documenting sentence.

    Prose is capitalised and at least three words. A tool directive, a shebang,
    a coding line, and a commented-out statement are all excluded, so the check
    fires only on a sentence a docstring should carry.
    """
    if is_directive_comment(text):
        return False
    if not text[:1].isupper() or len(text.split()) < 3:
        return False
    return not is_code_fragment(text)


def standalone_comment_blocks(
    path: Path, source: str
) -> Iterator[Sequence[PositionedComment]]:
    """Groups own-line comments into adjacent same-column blocks.

    A directive line, a trailing comment, a blank gap, or a column shift closes
    the open block, so each yielded block is one contiguous prose comment a
    reader sees as a paragraph.
    """
    block: list[PositionedComment] = []
    previous: tuple[int, int] | None = None
    for comment in extract_comments(path, source):
        lineno, column, string = comment.lineno, comment.column, comment.string
        if comment.is_trailing or is_directive_comment(comment_text(string)):
            if block:
                yield tuple(block)
            block, previous = [], None
            continue
        if previous is not None and previous != (lineno - 1, column):
            yield tuple(block)
            block = []
        block.append((lineno, column, string))
        previous = (lineno, column)
    if block:
        yield tuple(block)


def is_code_fragment(text: str) -> bool:
    """Reports whether a comment's text parses as commented-out Python.

    A fragment that parses to anything other than a bare name, attribute,
    comparison, or boolean expression is code: an assignment, import, call, or
    keyword statement. Those four expression shapes are the ones an English
    sentence parses into, so prose phrased around `is`, `in`, `and`, or `or`
    (`Cache is empty`) is not mistaken for code. The boundary is conservative:
    text that does not parse is prose, and a sentence parsing to another shape
    falls to code, so the rule under-fires rather than over-fires.
    """
    try:
        parsed = ast.parse(text)
    except (SyntaxError, ValueError):
        return False
    if len(parsed.body) != 1 or not isinstance(parsed.body[0], ast.Expr):
        return True
    return not isinstance(
        parsed.body[0].value, ast.Name | ast.Attribute | ast.Compare | ast.BoolOp
    )


def holds_brace_code(comments: Iterable[str]) -> bool:
    """Reports whether a run of `//` comments holds commented-out code.

    One line that reads as Java or TypeScript marks the whole run, since the
    lines around it (`name,` or `Save` between two JSX tags) can read as prose
    alone. A `#` comment never matches: `is_code_fragment` parses those. A
    prose line that happens to look like code hides its run from the caller,
    which costs a missed finding rather than a mangled statement.
    """
    return any(
        comment.startswith("//") and _BRACE_CODE_PATTERN.search(comment_text(comment))
        for comment in comments
    )


_BRACE_CODE_PATTERN = re.compile(
    r"""(?:[{(\[]|=>)$                      # an opened block, call, or list
    |^[})\]]+(?:[;,)\]}]|$)                 # a closer
    |^(?:\{\s*[\w$'"/{]|</?[A-Za-z>]|/>)     # an object or a JSX tag
    |^[\w$.]+(?:[(\[]|\s*=\s).*;$          # a call or an assignment
    |=>.*;$                                # an arrow function or its type
    |^(?:const|let|var|import|export|return|await|throw)\b.*;$
    |^[\w$]+\??:\s*(?:["'`\[{(\d]|true\b|false\b).*,$  # an object property
    """,
    re.VERBOSE,
)


def is_directive_comment(text: str) -> bool:
    """Reports whether a comment's text is a tool directive or coding line."""
    return bool(
        DIRECTIVE_COMMENT_PATTERN.match(text)
        or _CODING_DECLARATION_PATTERN.search(text)
    )
