"""Splits TypeScript and JSX source into comment, literal, and code tokens.

It is not a parser: where a `/` or `<` is ambiguous, it decides from the
surrounding text.
"""

import bisect
import re
from functools import lru_cache
from typing import Final, NamedTuple


class TypeScriptToken(NamedTuple):
    kind: str
    """A `_CODE_PATTERN` group name, `regex`, `template`, `jsx`, or `embed`."""
    text: str
    """The token's source text, delimiters included."""
    line: int
    """1-based line the token starts on."""
    column: int
    """0-based column the token starts at."""
    end_line: int
    """1-based line holding the token's last character."""


TYPESCRIPT_COMMENT_KINDS: Final = frozenset(
    {"line_comment", "block_comment", "doc_comment"}
)


def lex_typescript(source: str, *, has_jsx: bool) -> tuple[TypeScriptToken, ...]:
    """Splits TypeScript `source` into comment, literal, and code tokens.

    A template literal's text is a `template` token and a JSX tag's or
    element's text is a `jsx` token. The braces that embed code in either are
    `embed` tokens, so a `{` or `}` `op` token always belongs to the code. Each
    punctuation character is its own `op` token, so `=>` is two. An
    unterminated construct runs to the end of its line or the source rather
    than raising.

    Args:
        has_jsx: Whether `source` is a `.tsx` file. Elsewhere a `<` where a
            value is expected opens a type assertion or type parameters.

    Returns:
        Every token in source order, without whitespace.
    """
    return _lex(source, has_jsx=has_jsx)[0]


def is_cleanly_lexed(source: str, *, has_jsx: bool) -> bool:
    """Reports whether every bracket, literal, and comment in `source` closes.

    A misread `/`, `<`, or quote almost always leaves one of them open, so an
    unclean read means the tokens cannot be trusted to edit by.
    """
    tokens, is_closed = _lex(source, has_jsx=has_jsx)
    open_brackets: list[str] = []
    for token in tokens:
        if token.kind == "string" and not _STRING_END_PATTERN.search(token.text):
            return False
        if token.kind != "op":
            continue
        if token.text in _BRACKET_PAIRS:
            open_brackets.append(_BRACKET_PAIRS[token.text])
        elif token.text in _BRACKET_PAIRS.values() and (
            not open_brackets or open_brackets.pop() != token.text
        ):
            return False
    return is_closed and not open_brackets


_BRACKET_PAIRS = {"{": "}", "(": ")", "[": "]"}

_STRING_END_PATTERN = re.compile(r"""^(["']).*\1$""", re.DOTALL)


@lru_cache(maxsize=128)
def _lex(source: str, *, has_jsx: bool) -> tuple[tuple[TypeScriptToken, ...], bool]:
    """Returns the tokens of `source` and whether its last construct closed."""
    lexer = _Lexer(source, has_jsx=has_jsx)
    tokens = tuple(lexer.run())
    is_comment_open = (
        bool(tokens)
        and tokens[-1].kind in {"block_comment", "doc_comment"}
        and not tokens[-1].text.endswith("*/")
    )
    return tokens, lexer.is_closed and not is_comment_open


class _Lexer:
    """Reads one source, tracking the constructs the position is inside.

    Each entry of `_modes` is `block` or `value` for a plain brace, `embed` for
    code embedded in a template or JSX, `template` for a template literal, or
    `tag` and `children` for the two halves of a JSX element.
    """

    def __init__(self, source: str, *, has_jsx: bool) -> None:
        self._source = source
        self._has_jsx = has_jsx
        self._position = 0
        self._modes = ["block"]
        self._tokens: list[TypeScriptToken] = []
        self._previous: TypeScriptToken | None = None
        self._is_operand_next = True
        self._closed_mode = ""
        self._is_condition_keyword = False
        self._condition_parentheses: list[bool] = []
        self._line_starts = [0, *(m.end() for m in re.finditer("\n", source))]

    @property
    def is_closed(self) -> bool:
        """Whether no template, element, or brace is open."""
        return self._modes == ["block"]

    def run(self) -> list[TypeScriptToken]:
        """Reads the whole source and returns its tokens."""
        while self._position < len(self._source):
            mode = self._modes[-1]
            if mode == "template":
                self._read_template()
            elif mode == "tag":
                self._read_tag()
            elif mode == "children":
                self._read_children()
            else:
                self._read_code()
        return self._tokens

    def _closes_itself(self, start: int) -> bool:
        """Reports whether the tag whose name ends at `start` ends in `/>`."""
        depth = 0
        for match in _TAG_SCAN_PATTERN.finditer(self._source, start):
            text = match.group()
            if text == "{":
                depth += 1
            elif text == "}":
                depth -= 1
            elif depth == 0 and text in {"/>", ">"}:
                return text == "/>"
        return False

    def _emit(self, kind: str, end: int) -> None:
        """Appends the token running to `end` and moves past it."""
        start = self._position
        line = bisect.bisect_right(self._line_starts, start)
        token = TypeScriptToken(
            kind,
            self._source[start:end],
            line,
            start - self._line_starts[line - 1],
            bisect.bisect_right(self._line_starts, max(start, end - 1)),
        )
        self._tokens.append(token)
        self._position = end
        if kind not in TYPESCRIPT_COMMENT_KINDS:
            self._track_operand(token)
            self._previous = token

    def _match(self, pattern: re.Pattern[str]) -> re.Match[str] | None:
        return pattern.match(self._source, self._position)

    def _opens_block(self) -> bool:
        """Reports whether the `{` here opens statements, not a value.

        The `}` that closes a block starts a new statement, where a `/` opens a
        regular expression. The `}` of an object literal ends a value, which a
        `/` divides.
        """
        previous = self._previous
        if previous is None or not self._is_operand_next:
            return True
        return previous.text in _BLOCK_OPENERS

    def _opens_element(self) -> bool:
        """Reports whether the `<` here opens a JSX element.

        A generic arrow function, `<T>(value: T) => value`, looks the same up
        to its `>`, but only an element closes itself or has a closing tag. An
        element missing its closing tag is read as code.
        """
        opening = self._match(_ELEMENT_PATTERN)
        if opening is None:
            return False
        end = self._skip_type_arguments(opening.end())
        if opening.group("name") and self._closes_itself(end):
            return True
        name = re.escape(opening.group("name") or "")
        return re.compile(rf"</\s*{name}\s*>").search(self._source, end) is not None

    def _read_brace(self, match: re.Match[str]) -> str:
        """Enters or leaves a brace's mode and returns its token kind."""
        kind = match.lastgroup or "op"
        if match.group() == "{":
            self._modes.append("block" if self._opens_block() else "value")
        elif match.group() == "}" and len(self._modes) > 1:
            self._closed_mode = self._modes.pop()
            return "embed" if self._closed_mode == "embed" else kind
        return kind

    def _read_children(self) -> None:
        character = self._source[self._position]
        if character == "{":
            self._modes.append("embed")
            self._emit("embed", self._position + 1)
            return
        closing = self._match(_CLOSING_TAG_PATTERN)
        if closing is not None:
            _ = self._modes.pop()
            self._emit("jsx", closing.end())
            return
        if character == "<":
            self._modes.append("tag")
            self._emit("jsx", self._position + 1)
            return
        text = self._match(_CHILD_TEXT_PATTERN)
        self._emit("jsx", self._position + 1 if text is None else text.end())

    def _read_code(self) -> None:
        character = self._source[self._position]
        if character == "`":
            self._modes.append("template")
            self._emit("template", self._position + 1)
            return
        if character in "/<" and self._is_operand_next:
            if character == "/" and (regex := self._match(_REGEX_PATTERN)):
                self._emit("regex", regex.end())
                return
            if character == "<" and self._has_jsx and self._opens_element():
                self._modes.append("tag")
                self._emit("jsx", self._position + 1)
                return
        match = self._match(_CODE_PATTERN)
        if match is None or match.lastgroup is None:
            self._position += 1
            return
        if match.lastgroup == "space":
            self._position = match.end()
            return
        self._emit(self._read_brace(match), match.end())

    def _read_tag(self) -> None:
        character = self._source[self._position]
        if character == "{":
            self._modes.append("embed")
            self._emit("embed", self._position + 1)
            return
        if character == "<":
            end = self._skip_type_arguments(self._position)
            self._emit("jsx", max(end, self._position + 1))
            return
        if self._source.startswith("/>", self._position):
            _ = self._modes.pop()
            self._emit("jsx", self._position + 2)
            return
        if character == ">":
            self._modes[-1] = "children"
            self._emit("jsx", self._position + 1)
            return
        match = self._match(_TAG_PATTERN)
        if match is None or match.lastgroup is None:
            self._emit("jsx", self._position + 1)
        elif match.lastgroup == "space":
            self._position = match.end()
        else:
            self._emit(match.lastgroup, match.end())

    def _read_template(self) -> None:
        match = self._match(_TEMPLATE_TEXT_PATTERN)
        if match is not None:
            self._emit("template", match.end())
            return
        if self._source.startswith("${", self._position):
            self._modes.append("embed")
            self._emit("embed", self._position + 2)
            return
        _ = self._modes.pop()
        self._emit("template", self._position + 1)

    def _skip_type_arguments(self, start: int) -> int:
        """Returns the end of the type arguments at `start`, if any open there.

        `start` comes back unchanged where no `<` opens or none balances it.
        """
        depth = 0
        for match in _TYPE_ARGUMENT_PATTERN.finditer(self._source, start):
            text = match.group()
            if text == "<":
                depth += 1
            elif text == ">":
                depth -= 1
            if depth == 0:
                return match.end() if text == ">" else start
        return start

    def _track_bracket(self, bracket: str) -> None:
        """Records whether a value can follow a `(`, `)`, or `}`."""
        if bracket == "(":
            self._condition_parentheses.append(self._is_condition_keyword)
            self._is_operand_next = True
        elif bracket == ")":
            # A statement follows the condition of an `if` or a loop
            is_condition = self._condition_parentheses[-1:] == [True]
            del self._condition_parentheses[-1:]
            self._is_operand_next = is_condition
        else:
            self._is_operand_next = self._closed_mode == "block"

    def _track_operand(self, token: TypeScriptToken) -> None:
        """Records whether a value can follow `token`, the one just read."""
        text = token.text
        if token.kind == "op" and text in {"(", ")", "}"}:
            self._track_bracket(text)
        elif token.kind == "ident":
            is_property = self._previous is not None and self._previous.text == "."
            self._is_operand_next = text in _OPERAND_KEYWORDS and not is_property
        elif token.kind != "op":
            self._is_operand_next = text in {"{", "${"}
        elif text not in _PREFIX_OR_POSTFIX:
            self._is_operand_next = text != "]"
        self._is_condition_keyword = (
            token.kind == "ident"
            and text in _CONDITION_KEYWORDS
            and (self._previous is None or self._previous.text != ".")
        )


_STRING = r""""(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?"""

_COMMENTS = (
    ("space", r"\s+"),
    ("doc_comment", r"/\*\*(?!/)(?:.*?\*/|.*)"),
    ("block_comment", r"/\*(?:.*?\*/|.*)"),
    ("line_comment", r"//[^\n]*"),
)


def _alternation(groups: tuple[tuple[str, str], ...]) -> re.Pattern[str]:
    """Compiles named groups into one pattern, the first match winning."""
    return re.compile(
        "|".join(f"(?P<{name}>{pattern})" for name, pattern in groups), re.DOTALL
    )


_CODE_PATTERN = _alternation(
    (
        *_COMMENTS,
        ("string", _STRING),
        ("number", r"\.?\d(?:[eE][+-](?=\d)|[\w.])*"),
        ("ident", r"[#@]?[^\W\d][\w$]*|[#@]?\$[\w$]*"),
        ("op", r"\+\+|--|<<|."),
    )
)

# A JSX attribute string has no escapes and may span lines
_TAG_PATTERN = _alternation((*_COMMENTS, ("jsx", r"""[\w$.:-]+|"[^"]*"|'[^']*'""")))

_REGEX_PATTERN = re.compile(
    r"/(?![*/])(?:\\[^\n]|\[(?:\\[^\n]|[^\]\\\n])*\]|[^/\\\[\n])+/[a-z]*"
)

_ELEMENT_PATTERN = re.compile(
    r"<\s*(?P<name>(?:[^\W\d]|\$)[\w$.:-]*)?(?!\s+extends\s*[^\s=>/])(?=[\s/>{<])"
)

_TAG_SCAN_PATTERN = re.compile(
    r"""/\*.*?\*/|//[^\n]*|"[^"]*"|'[^']*'|`(?:\\.|[^`\\])*`|=>|/>|[{}>]"""
    + rf"|(?<=[{{(,=:]){_REGEX_PATTERN.pattern}",
    re.DOTALL,
)

_TYPE_ARGUMENT_PATTERN = re.compile(
    r"""/\*.*?\*/|//[^\n]*|"[^"\n]*"|'[^'\n]*'|=>|<|>|[^\s<>"'=/]+|[=/]""", re.DOTALL
)

_TEMPLATE_TEXT_PATTERN = re.compile(r"(?:\\.|\$(?!\{)|[^`\\$])+", re.DOTALL)

_CLOSING_TAG_PATTERN = re.compile(r"<\s*/[^>]*>")

_CHILD_TEXT_PATTERN = re.compile(r"[^<{]+")

# Each follows a value as readily as it precedes one, so it changes nothing
_PREFIX_OR_POSTFIX = frozenset({"!", "++", "--"})

# The `>` ends an arrow or a generic return type
_BLOCK_OPENERS = frozenset({";", "{", "}", ")", ">", "do", "else"})

_CONDITION_KEYWORDS = frozenset({"if", "for", "while", "with"})

_OPERAND_KEYWORDS = frozenset(
    {
        "await",
        "case",
        "default",
        "delete",
        "do",
        "else",
        "extends",
        "in",
        "instanceof",
        "new",
        "of",
        "return",
        "throw",
        "typeof",
        "void",
        "yield",
    }
)
