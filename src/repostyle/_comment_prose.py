"""Classifies comments as tool directives, commented-out code, or prose."""

import ast
import re
from collections.abc import Iterator, Sequence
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


def commented_code_spans(path: Path, source: str) -> Iterator[tuple[int, int]]:
    """Yields the line span of each `//` comment run that holds code.

    One line that reads as Java or TypeScript marks its whole run, since the
    lines around it (`name,` or `Save` between two JSX tags) can read as prose
    alone. A prose line that happens to look like code hides its run from the
    prose rules, which costs a missed finding rather than a mangled statement.
    A `#` comment never matches: `is_code_fragment` parses those.
    """
    for comment in extract_comments(path, source):
        if comment.is_trailing and _is_brace_code(comment.string):
            yield comment.lineno, comment.lineno
    for block in standalone_comment_blocks(path, source):
        if any(_is_brace_code(string) for _, _, string in block):
            yield block[0][0], block[-1][0]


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


def _is_brace_code(comment: str) -> bool:
    """Reports whether one `//` comment line reads as Java or TypeScript."""
    if not comment.startswith("//"):
        return False
    code = _TRAILING_NOTE_PATTERN.sub("", comment_text(comment))
    return _BRACE_CODE_PATTERN.search(code) is not None


# A second comment closing a commented-out line: `// go(); // why`
_TRAILING_NOTE_PATTERN = re.compile(r"\s+//.*$")

_BRACE_CODE_PATTERN = re.compile(
    r"""(?:[{(\[]|=>)$                      # an opened block, call, or list
    |^[})\]]+(?:[;,)\]}]|$)                 # a closer
    |^(?:\{\s*[\w$'"/{]|</?[A-Za-z>]|/>)     # an object or a JSX tag
    |^(?:await\s+)?[\w$.]+\(.*\)$            # a call
    |^[\w$.]+[(\[].*;$                      # a call with its semicolon
    |^[\w$.]+\s=\s|\s=\s.*;$                # an assignment or a declaration
    |=>.*;$                                # an arrow function or its type
    |^(?:const|let|var)\s.*=               # a declaration
    |^(?:import|export)\s.*(?:["'{*]|=\s)  # a module statement
    |^(?:return|throw|await)\b.*;$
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
