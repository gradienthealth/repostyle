"""Finds the names a TypeScript source declares."""

from collections.abc import Iterator, Sequence
from typing import NamedTuple

from repostyle.languages._typescript_lexer import (
    TYPESCRIPT_COMMENT_KINDS,
    TypeScriptToken,
    lex_typescript,
)


class TypeScriptName(NamedTuple):
    text: str
    line: int
    """1-based line of the name."""
    column: int
    """0-based column of the name."""


def typescript_names(source: str, *, has_jsx: bool) -> Iterator[TypeScriptName]:
    """Yields each variable, function, type, and parameter `source` names.

    A name another module or a service may have fixed is left out: a property,
    a method, an import, and a shorthand key in a destructuring pattern. A key
    renamed there (`{ id: rowId }`) yields its new name. Without a parser, some
    parameters are missed, such as those of a method with a return type.
    """
    code = [
        token
        for token in lex_typescript(source, has_jsx=has_jsx)
        if token.kind not in TYPESCRIPT_COMMENT_KINDS
    ]
    scanner = _NameScanner(code)
    for index in range(len(code)):
        for token in scanner.names_at(index):
            yield TypeScriptName(token.text, token.line, token.column)


class _NameScanner:
    """Reads the names introduced at a position in one source's tokens."""

    def __init__(self, code: Sequence[TypeScriptToken]) -> None:
        self._code = code
        self._closers = _closers(code)

    def names_at(self, index: int) -> Iterator[TypeScriptToken]:
        """Yields the names the token at `index` introduces."""
        token = self._code[index]
        if token.kind == "op" and token.text == "(":
            if self._opens_parameters(index):
                yield from self._parameters(index)
        elif token.kind == "ident" and self._text(index - 1) not in {".", "as"}:
            if self._is_lone_parameter(index):
                yield token
            elif token.text in _VARIABLE_KEYWORDS:
                yield from self._binding(index + 1)
            elif self._declares_next(index):
                yield self._code[index + 1]

    def _binding(self, index: int) -> Iterator[TypeScriptToken]:
        """Yields the names bound by the name or pattern at `index`."""
        if index >= len(self._code):
            return
        if self._code[index].kind == "ident":
            if self._code[index].text != "enum":
                yield self._code[index]
        elif self._text(index) in {"[", "{"}:
            yield from self._pattern(index)

    def _declares_next(self, index: int) -> bool:
        """Reports whether the keyword at `index` declares the next name."""
        followers = _DECLARATION_FOLLOWERS.get(self._code[index].text)
        return (
            followers is not None
            and index + 2 < len(self._code)
            and self._code[index + 1].kind == "ident"
            and self._text(index + 2) in followers
        )

    def _default_end(self, position: int, stop: int) -> int:
        """Returns where the default value after the `=` at `position` ends."""
        while position < stop and self._text(position) != ",":
            position = self._closers.get(position, position) + 1
        return position

    def _is_arrow(self, index: int) -> bool:
        return self._text(index) == "=" and self._text(index + 1) == ">"

    def _is_bound(self, position: int, opener: str) -> bool:
        """Reports whether a pattern binds the name at `position`."""
        if self._code[position].kind != "ident":
            return False
        before = self._text(position - 1)
        if opener == "{":
            return before in {":", "."}
        return before in {"[", ",", "."}

    def _is_lone_parameter(self, index: int) -> bool:
        """Reports whether `index` holds `row` in `row => row.id`.

        A return type (`(): Row => row`) can also stand before the arrow, so
        only a name after an operator that no type follows counts.
        """
        return self._is_arrow(index + 1) and self._text(index - 1) in _BEFORE_ARROW

    def _is_prefix(self, position: int) -> bool:
        """Reports whether what is here comes before a parameter's name."""
        token = self._code[position]
        if token.text in _PARAMETER_MODIFIERS:
            return self._code[position + 1].kind == "ident"
        return token.text in {".", "(", ")"} or token.text.startswith("@")

    def _nesting(self, position: int) -> int:
        """Returns the change in depth at `position`, counting `<>` too."""
        token = self._code[position]
        if token.kind != "op":
            return 0
        if token.text in "([{<":
            return 1
        is_arrow = token.text == ">" and self._text(position - 1) == "="
        return -1 if token.text in ")]}>" and not is_arrow else 0

    def _opens_parameters(self, index: int) -> bool:
        """Reports whether the `(` at `index` opens a parameter list."""
        close = self._closers.get(index)
        if close is None:
            return False
        before = self._text(index - 1)
        if "function" in {before, self._text(index - 2)} or self._is_arrow(close + 1):
            return True
        if self._text(close + 1) == "{" and self._code[index - 1].kind == "ident":
            return before not in _STATEMENT_KEYWORDS
        # Only a parameter is written `name: Type` or `@decorated` after a `(`
        if self._text(index + 1).startswith("@"):
            return True
        annotation = index + 2 + (self._text(index + 2) == "?")
        return self._code[index + 1].kind == "ident" and self._text(annotation) == ":"

    def _parameters(self, index: int) -> Iterator[TypeScriptToken]:
        """Yields each name bound by the parameter list opening at `index`."""
        depth = 0
        is_start = True
        for position in range(index + 1, self._closers[index]):
            if is_start and depth == 0 and not self._is_prefix(position):
                yield from self._binding(position)
                is_start = False
            depth += self._nesting(position)
            is_start = is_start or (depth == 0 and self._text(position) == ",")

    def _pattern(self, index: int) -> Iterator[TypeScriptToken]:
        """Yields the names a destructuring pattern at `index` binds."""
        close = self._closers.get(index, index)
        position = index + 1
        while position < close:
            text = self._text(position)
            if text == "=":
                position = self._default_end(position, close)
                continue
            if text in {"[", "{"}:
                yield from self._pattern(position)
                position = self._closers.get(position, close)
            elif self._is_bound(position, self._text(index)):
                yield self._code[position]
            position += 1

    def _text(self, index: int) -> str:
        return self._code[index].text if 0 <= index < len(self._code) else ""


def _closers(code: Sequence[TypeScriptToken]) -> dict[int, int]:
    """Maps each opening bracket's index to its closing one's."""
    closers: dict[int, int] = {}
    openers: list[int] = []
    for index, token in enumerate(code):
        if token.kind != "op":
            continue
        if token.text in "([{":
            openers.append(index)
        elif token.text in ")]}" and openers:
            closers[openers.pop()] = index
    return closers


_VARIABLE_KEYWORDS = frozenset({"const", "let", "var"})

# What follows the name, which tells a declaration from a use of the word
_DECLARATION_FOLLOWERS = {
    "class": frozenset({"{", "<", "extends", "implements"}),
    "enum": frozenset({"{"}),
    "function": frozenset({"(", "<"}),
    "interface": frozenset({"{", "<", "extends"}),
    "type": frozenset({"=", "<"}),
}

_BEFORE_ARROW = frozenset({"(", ",", "=", "async", "return", ">", ""})

_STATEMENT_KEYWORDS = frozenset({"await", "for", "if", "switch", "while", "with"})

_PARAMETER_MODIFIERS = frozenset(
    {"override", "private", "protected", "public", "readonly"}
)
