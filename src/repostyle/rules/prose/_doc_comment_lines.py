"""Splits a `/** */` comment into the lines its prose segmenter reads."""

import re
from collections.abc import Mapping, Sequence

from repostyle.languages import JavaToken, TypeScriptToken
from repostyle.rules.prose._prose_sources import DocLine


def doc_comment_lines(
    token: JavaToken | TypeScriptToken, source_lines: list[str]
) -> tuple[DocLine, ...]:
    """Splits a `/** */` token into gutter-stripped, position-tagged lines.

    Each line's text starts after the `/**` opener or the `*` gutter and ends
    before the `*/` closer, so a column indexes the source line itself. The
    relative indent counts the spaces past the gutter's single separator, the
    indent a formatter gives a wrapped block-tag continuation.
    """
    lines: list[DocLine] = []
    for offset in range(token.end_line - token.line + 1):
        lineno = token.line + offset
        line = source_lines[lineno - 1]
        start = token.column + 3 if offset == 0 else _gutter_end(line)
        end = len(line)
        if lineno == token.end_line:
            end = _token_end(token) - 2
        body = line[start:end]
        text = body.strip()
        column = start + len(body) - len(body.lstrip())
        relative = max(0, len(body) - len(body.lstrip()) - 1) if text else 0
        lines.append(DocLine(lineno, column, relative, text))
    return tuple(lines)


def _gutter_end(line: str) -> int:
    """Returns the column just past a continuation line's `*` gutter."""
    stripped = line.lstrip()
    start = len(line) - len(stripped)
    if stripped.startswith("*") and not stripped.startswith("*/"):
        return start + 1
    return start


def blanked_prose_lines(
    lines: Sequence[DocLine], source_lines: list[str], markup: re.Pattern[str]
) -> Mapping[int, str]:
    """Returns each comment line with every non-prose column blanked.

    The gutter, the delimiters, and every `markup` match become spaces, so an
    offset into the result is an offset into the source line. The comment is
    blanked as one text, so a match wrapped across lines is blanked whole.
    """
    regions = [_blank_outside(source_lines[line.lineno - 1], line) for line in lines]
    blanked = markup.sub(_spaces, "\n".join(regions))
    return dict(zip((line.lineno for line in lines), blanked.split("\n"), strict=True))


def _blank_outside(line: str, doc_line: DocLine) -> str:
    """Blanks every column of `line` outside the doc line's own text."""
    start = doc_line.column
    end = start + len(doc_line.text)
    return " " * start + line[start:end] + " " * (len(line) - end)


def _spaces(match: re.Match[str]) -> str:
    """Returns `match` with every character but a line break made a space."""
    return re.sub(r"[^\n]", " ", match.group())


def _token_end(token: JavaToken | TypeScriptToken) -> int:
    """Returns the column just past a token's last character on its last line.

    Code or another comment can follow a comment's `*/` on the same line, so
    the comment ends where its token does, not at the line's last `*/`.
    """
    if token.line == token.end_line:
        return token.column + len(token.text)
    return len(token.text.rsplit("\n", 1)[-1])
