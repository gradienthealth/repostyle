"""TypeScript test rules."""

import re
from collections.abc import Iterator, Sequence
from pathlib import Path

from repostyle.languages import (
    TSX,
    TYPESCRIPT_COMMENT_KINDS,
    TypeScriptToken,
    language_for,
    lex_typescript,
)
from repostyle.rules._violation import RS_SLEEPY_TEST, Violation


def check_typescript_sleepy_test(path: Path, source: str) -> Iterator[Violation]:
    """Rejects a fixed wait in a TypeScript test.

    Playwright's `page.waitForTimeout(...)` and an awaited
    `new Promise((resolve) => setTimeout(resolve, 100))` are both slow and
    flaky. A delay of zero, which only yields to the event loop, is accepted.
    """
    language = language_for(path)
    if language is None or not language.is_test_file(path):
        return
    code = [
        token
        for token in lex_typescript(source, has_jsx=language is TSX)
        if token.kind not in TYPESCRIPT_COMMENT_KINDS
    ]
    for index in range(len(code)):
        timer = _sleep_call(code, index)
        if timer is not None:
            yield Violation(
                timer.line,
                timer.column + 1,
                RS_SLEEPY_TEST,
                f"`{timer.text}(...)` in a test is slow and flaky; wait on a "
                + "condition or use fake timers",
            )


def _sleep_call(code: Sequence[TypeScriptToken], index: int) -> TypeScriptToken | None:
    """Returns the fixed wait that starts at `index`, if one does."""
    if _texts(code, index, 3) == [".", "waitForTimeout", "("]:
        return None if _is_zero(code, index + 3) else code[index + 1]
    if _texts(code, index, 3) != ["await", "new", "Promise"]:
        return None
    window = code[index + 3 : index + 3 + _EXECUTOR_TOKENS]
    match = _TIMER_PATTERN.match(" ".join(token.text for token in window))
    if match is None:
        return None
    timer = match.string[: match.start("timer")].count(" ")
    is_zero = _is_zero(window, timer + 4)
    return None if is_zero else window[timer]


def _is_zero(code: Sequence[TypeScriptToken], index: int) -> bool:
    texts = _texts(code, index, 2)
    return texts[:1] == ["0"] and texts[1:] in ([","], [")"])


# An executor that starts by passing its own resolve callback to a timer
_TIMER_PATTERN = re.compile(
    r"(?:< \w+ > )?\( (?:\( )?(?P<resolve>[\w$]+) [^=]*= > (?:\{ )?"
    + r"(?P<timer>setTimeout) \( (?P=resolve) ,"
)

# Enough for `<void>((resolve, reject) => { setTimeout(resolve, 0, value`
_EXECUTOR_TOKENS = 24


def _texts(code: Sequence[TypeScriptToken], start: int, count: int) -> list[str]:
    return [token.text for token in code[start : start + count]]
