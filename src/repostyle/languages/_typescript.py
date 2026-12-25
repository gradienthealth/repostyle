"""TypeScript comment extraction, block spans, and test-file layout."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from repostyle._paths import posix
from repostyle.languages._model import CommentToken
from repostyle.languages._typescript_lexer import (
    TYPESCRIPT_COMMENT_KINDS,
    TypeScriptToken,
    is_cleanly_lexed,
    lex_typescript,
)


def typescript_comments(
    source: str, *, has_jsx: bool = False
) -> Iterator[CommentToken]:
    """Yields each `//` line comment in TypeScript `source`.

    Block comments are not yielded, JSDoc and JSX's `{/* */}` included.
    """
    lines = source.split("\n")
    for token in lex_typescript(source, has_jsx=has_jsx):
        if token.kind != "line_comment":
            continue
        prefix = lines[token.line - 1][: token.column]
        text = token.text.rstrip("\r")
        yield CommentToken(token.line, token.column, text, bool(prefix.strip()))


def typescript_block_spans(
    source: str, *, has_jsx: bool = False
) -> Iterator[tuple[int, int]]:
    """Yields the inclusive line span of each statement in `source`.

    A declaration's span starts at its JSDoc or first decorator. An `if` runs
    through its `else` branches, and a `try` through its `catch` and `finally`
    blocks. A statement nested in a body yields its own span, and so does an
    object literal that ends another one.

    Formatted source is assumed: a statement written without its `;` runs on
    into the next one.
    """
    tokens = [
        token
        for token in lex_typescript(source, has_jsx=has_jsx)
        if token.kind not in TYPESCRIPT_COMMENT_KINDS or token.kind == "doc_comment"
    ]
    scanner = _StatementScanner(tokens)
    for index in range(len(tokens)):
        yield from scanner.consume(index)


def typescript_unfixable_lines(source: str, *, has_jsx: bool = False) -> frozenset[int]:
    """Returns the 1-based lines of `source` whose comments must not be edited.

    The lexer can misread code as a comment, so a comment is safe to rewrite
    only when it starts its own line in a file that lexes cleanly. A file that
    does not lex cleanly returns every line.
    """
    lines = source.split("\n")
    if not is_cleanly_lexed(source, has_jsx=has_jsx):
        return frozenset(range(1, len(lines) + 1))
    return frozenset(
        lineno
        for token in lex_typescript(source, has_jsx=has_jsx)
        if token.kind in TYPESCRIPT_COMMENT_KINDS
        and lines[token.line - 1][: token.column].strip()
        for lineno in range(token.line, token.end_line + 1)
    )


class _StatementScanner:
    """Tracks the open statement inside each pair of enclosing braces."""

    def __init__(self, tokens: Sequence[TypeScriptToken]) -> None:
        self._tokens = tokens
        self._frames = [_Frame(start=None, keyword="", depth=0)]

    def consume(self, index: int) -> Iterator[tuple[int, int]]:
        """Reads the token at `index`, yielding the span it ends, if any."""
        token = self._tokens[index]
        frame = self._frames[-1]
        if frame.start is None:
            frame.start, frame.keyword = token.line, ""
        if not frame.keyword and not _is_modifier(token):
            frame.keyword = token.text
        if token.kind != "op":
            return
        frame.depth += _GROUP_DEPTHS.get(token.text, 0)
        if token.text == "{":
            self._frames.append(_Frame(start=None, keyword="", depth=0))
        elif token.text == "}":
            if len(self._frames) > 1:
                _ = self._frames.pop()
            if self._is_block_end(index):
                yield from self._end(token.line)
        elif token.text == ";" and self._text_after(index) != "else":
            yield from self._end(token.line)

    def _end(self, line: int) -> Iterator[tuple[int, int]]:
        """Yields and closes the open statement, unless a bracket is open."""
        frame = self._frames[-1]
        if frame.depth <= 0:
            yield frame.start or line, line
            frame.start = None

    def _is_block_end(self, index: int) -> bool:
        """Reports whether the `}` at `index` ends the statement around it."""
        if index + 1 == len(self._tokens):
            return True
        following = self._tokens[index + 1]
        if following.text == "while":
            return self._frames[-1].keyword != "do"
        if following.kind == "ident":
            return following.text not in _CONTINUATIONS
        if following.text in _GROUP_OPENERS:
            is_new_line = following.line > self._tokens[index].line
            return is_new_line and self._frames[-1].keyword in _BRACE_ENDED_KEYWORDS
        return following.kind in {"doc_comment", "regex"} or following.text == "}"

    def _text_after(self, index: int) -> str:
        following = index + 1
        return self._tokens[following].text if following < len(self._tokens) else ""


@dataclass
class _Frame:
    start: int | None
    """1-based line the open statement starts on, `None` between statements."""
    keyword: str
    """The open statement's first token after its JSDoc and modifiers."""
    depth: int
    """How many parentheses and square brackets are open."""


# A `;` inside these belongs to a `for` header, not to a statement's end
_GROUP_DEPTHS = {"(": 1, "[": 1, ")": -1, "]": -1}


def _is_modifier(token: TypeScriptToken) -> bool:
    return token.kind == "doc_comment" or token.text in _MODIFIERS


_GROUP_OPENERS = frozenset({"(", "[", "{"})

_BRACE_ENDED_KEYWORDS = frozenset(
    {
        "async",
        "class",
        "enum",
        "for",
        "function",
        "if",
        "interface",
        "namespace",
        "switch",
        "try",
        "while",
    }
)

_MODIFIERS = frozenset({"abstract", "declare", "default", "export"})

_CONTINUATIONS = frozenset(
    {
        "as",
        "catch",
        "else",
        "extends",
        "finally",
        "from",
        "in",
        "instanceof",
        "of",
        "satisfies",
    }
)


def is_typescript_test_file(path: Path) -> bool:
    """Reports whether a path holds TypeScript tests.

    A test file is named `*.test.ts` or `*.spec.ts`, in any TypeScript suffix,
    or sits in a `__tests__` directory.
    """
    text = posix(path)
    return "__tests__/" in text or _TEST_NAME_PATTERN.search(text) is not None


_TEST_NAME_PATTERN = re.compile(r"\.(?:test|spec)\.[cm]?tsx?$")
