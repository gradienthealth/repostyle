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
    names are missed, such as `b` in `const a = 1, b = 2` and the parameters of
    an arrow function with an annotated return type.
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
            and self._text(index - 1) != "import"
            and index + 2 < len(self._code)
            and self._code[index + 1].kind == "ident"
            and self._text(index + 2) in followers
        )

    def _default_end(self, position: int, stop: int) -> int:
        """Returns where the default value after the `=` at `position` ends."""
        while position < stop and self._text(position) != ",":
            if self._text(position) == "<":
                position = self._type_arguments_end(position, stop)
            else:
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

    def _is_computed_key(self, position: int, opener: int) -> bool:
        """Reports whether `position` holds the `[` of `{ [key]: value }`."""
        return (
            self._text(opener) == "{"
            and self._text(position) == "["
            and self._text(position - 1) in {"{", ","}
        )

    def _is_function_keyword(self, index: int) -> bool:
        """Reports whether `index` follows `function`, or `function` and a name."""
        texts = [self._text(index - offset) for offset in (1, 2, 3)]
        return "function" in texts[:2] and texts[texts.index("function") + 1] != "."

    def _is_lone_parameter(self, index: int) -> bool:
        """Reports whether `index` holds `row` in `row => row.id`.

        A return type (`(): Row => row`) can also stand before the arrow, so
        only a name after an operator that no type follows counts.
        """
        return self._is_arrow(index + 1) and self._text(index - 1) in _BEFORE_ARROW

    def _name_start(self, position: int) -> int:
        """Returns where the name or pattern of the parameter here starts."""
        while self._text(position).startswith("@"):
            position += 1
            while self._text(position) == ".":
                position += 2
            if self._text(position) == "(":
                position = self._closers.get(position, position) + 1
        while self._text(position) == "." or (
            self._text(position) in _PARAMETER_MODIFIERS
            and self._code[position + 1].kind == "ident"
        ):
            position += 1
        return position

    def _opens_parameters(self, index: int) -> bool:
        """Reports whether the `(` at `index` opens a parameter list."""
        close = self._closers.get(index)
        if close is None:
            return False
        before = self._text(index - 1)
        if self._is_arrow(close + 1) or self._is_function_keyword(index):
            return True
        if self._text(close + 1) == "{" and self._code[index - 1].kind == "ident":
            return before not in _STATEMENT_KEYWORDS
        # Only a parameter is written `name: Type` or `@decorated` after a `(`
        if self._text(index + 1).startswith("@"):
            return True
        annotation = index + 2 + (self._text(index + 2) == "?")
        return self._code[index + 1].kind == "ident" and self._text(annotation) == ":"

    def _parameter_end(self, position: int, stop: int) -> int:
        """Returns the index of the `,` after the parameter, or `stop`."""
        depth = 0
        while position < stop:
            text = self._text(position)
            is_arrow = self._is_arrow(position)
            if text == "=" and not is_arrow:
                return self._default_end(position, stop)
            if text == "," and depth == 0:
                return position
            depth += (text == "<") - (text == ">")
            position = self._closers.get(position, position) + 1 + is_arrow
        return stop

    def _parameters(self, index: int) -> Iterator[TypeScriptToken]:
        """Yields each name bound by the parameter list opening at `index`."""
        close = self._closers[index]
        position = index + 1
        while position < close:
            position = self._name_start(position)
            if position < close:
                yield from self._binding(position)
            position = self._parameter_end(position, close) + 1

    def _pattern(self, index: int) -> Iterator[TypeScriptToken]:
        """Yields the names a destructuring pattern at `index` binds."""
        openers = [index] if index in self._closers else []
        position = index + 1
        while openers:
            close = self._closers[openers[-1]]
            text = self._text(position)
            if position >= close:
                position = close + 1
                _ = openers.pop()
            elif text == "=":
                position = self._default_end(position, close)
            elif self._is_computed_key(position, openers[-1]):
                position = self._closers[position] + 1
            else:
                if text in {"[", "{"}:
                    openers.append(position)
                elif self._is_bound(position, self._text(openers[-1])):
                    yield self._code[position]
                position += 1

    def _type_arguments_end(self, position: int, stop: int) -> int:
        """Returns the end of the call's type arguments at the `<` here.

        Where the `<` compares instead, the end is the position after it.
        """
        depth = 0
        for end in range(position, stop):
            text = self._text(end)
            depth += (text == "<") - (text == ">")
            if depth == 0:
                return end + 1 if self._text(end + 1) == "(" else position + 1
            if self._code[end].kind != "ident" and text not in _TYPE_OPERATORS:
                break
        return position + 1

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

_TYPE_OPERATORS = frozenset({"<", ">", ",", ".", "|", "&", "[", "]"})
