"""TypeScript test rules."""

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
    for index, token in enumerate(code):
        if token.kind != "ident":
            continue
        if token.text == "waitForTimeout":
            is_sleep = _texts(code, index - 1, 1) == ["."]
        else:
            is_sleep = token.text == "setTimeout" and _is_awaited_timer(code, index)
        if is_sleep and _texts(code, index + 1, 1) == ["("]:
            yield Violation(
                token.line,
                token.column + 1,
                RS_SLEEPY_TEST,
                f"`{token.text}(...)` in a test is slow and flaky; wait on a "
                + "condition or use fake timers",
            )


def _is_awaited_timer(code: Sequence[TypeScriptToken], index: int) -> bool:
    """Reports whether the `setTimeout` at `index` only resolves a promise."""
    start = next(
        (
            position
            for position in range(index - 1, max(index - _EXECUTOR_TOKENS, 1), -1)
            if code[position].text == "Promise"
        ),
        None,
    )
    if start is None or _texts(code, start - 2, 2) != ["await", "new"]:
        return False
    is_bare_resolve = _texts(code, index + 3, 1) == [","]
    return is_bare_resolve and _texts(code, index + 4, 2) != ["0", ")"]


# Covers `Promise<void>((resolve) => { setTimeout`
_EXECUTOR_TOKENS = 14


def _texts(code: Sequence[TypeScriptToken], start: int, count: int) -> list[str]:
    return [token.text for token in code[max(start, 0) : start + count]]
