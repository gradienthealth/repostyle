"""Typed readers and runtime guards for configuration and JSON values."""

import re
from collections.abc import Mapping, Sequence
from typing import Final, TypeGuard

# A banned-import rule: a path `glob` and the module sources it forbids
BannedImportRule = tuple[str, frozenset[str]]

_POSITIVE_INT_SETTINGS: Final[Mapping[str, int]] = {
    "max-source-file-lines": 400,
    "max-test-file-lines": 500,
    "package-module-limit": 30,
    "parallel-construction-min-pairs": 8,
}
"""Maps each positive integer setting a rule reads to its default."""


def validate_rule_settings(config: Mapping[str, object] | None) -> None:
    """Validates rule-level settings in `[tool.repostyle]`.

    Raises:
        ValueError: When `banned-imports`, `comment-tags`,
            `comment-ticket-pattern`, or a positive integer setting is
            malformed.
    """
    if not config:
        return
    for key in _POSITIVE_INT_SETTINGS:
        _ = positive_int(config, key)
    _ = banned_imports(config)
    _ = comment_tags(config, ())
    _ = comment_ticket_pattern(config, "")


def banned_imports(table: Mapping[str, object]) -> tuple[BannedImportRule, ...]:
    """Reads and validates the `banned-imports` table from `table`.

    Raises:
        ValueError: When `banned-imports` is not a table or any glob maps to
            something other than a list of strings.
    """
    raw = table.get("banned-imports")
    if raw is None:
        return ()
    if not is_str_mapping(raw):
        message = (
            f"invalid `banned-imports` value {raw!r}: expected a table "
            + "mapping path globs to arrays of module names"
        )
        raise ValueError(message)
    rules: list[BannedImportRule] = []
    for glob, sources in raw.items():
        if not is_str_sequence(sources):
            message = (
                f"invalid `banned-imports` entry for {glob!r}: "
                + "expected an array of module name strings"
            )
            raise ValueError(message)
        rules.append((glob, frozenset(sources)))
    return tuple(rules)


def bool_config(table: Mapping[str, object], key: str) -> bool:
    """Reads a boolean flag from a repostyle config table under `key`.

    Returns:
        The configured boolean, or `False` when `key` is absent or non-boolean.
    """
    value = table.get(key)
    return value if isinstance(value, bool) else False


def comment_tags(
    table: Mapping[str, object], default: tuple[str, ...]
) -> tuple[str, ...]:
    """Reads and validates `comment-tags`, falling back to `default` if unset.

    Raises:
        ValueError: When `comment-tags` is present and not a list of strings.
    """
    if "comment-tags" not in table:
        return default
    raw = table["comment-tags"]
    if not is_str_sequence(raw):
        message = (
            f"invalid `comment-tags` value {raw!r}: expected an array of tag strings"
        )
        raise ValueError(message)
    return tuple(raw)


def comment_ticket_pattern(table: Mapping[str, object], default: str) -> str:
    """Reads and validates `comment-ticket-pattern`, falling back to `default`.

    Raises:
        ValueError: When `comment-ticket-pattern` is present and not a valid
            regular expression string.
    """
    if "comment-ticket-pattern" not in table:
        return default
    raw = table["comment-ticket-pattern"]
    if isinstance(raw, str):
        try:
            _ = re.compile(rf"(?:{raw})")
        except re.error as error:
            message = f"invalid `comment-ticket-pattern` regex {raw!r}: {error}"
            raise ValueError(message) from error
        return raw
    message = f"invalid `comment-ticket-pattern` value {raw!r}: expected a regex string"
    raise ValueError(message)


def positive_int(table: Mapping[str, object], key: str) -> int:
    """Reads the positive integer under `key`, or its default when it is unset.

    Args:
        table: The `[tool.repostyle]` settings.
        key: A key of `_POSITIVE_INT_SETTINGS`, which holds its default, so
            startup validation covers every integer setting a rule reads.

    Raises:
        ValueError: When `key` is set to anything but a positive integer,
            including a boolean.
    """
    configured = table.get(key, _POSITIVE_INT_SETTINGS[key])
    if (
        not isinstance(configured, int)
        or isinstance(configured, bool)
        or configured <= 0
    ):
        message = f"invalid `{key}` value {configured!r}: expected a positive integer"
        raise ValueError(message)
    return configured


def string_list(table: Mapping[str, object], key: str) -> tuple[str, ...]:
    """Returns the nonempty strings configured under `key`."""
    configured = table.get(key, ())
    if isinstance(configured, str):
        configured = (configured,)
    if not _is_object_sequence(configured):
        return ()
    return tuple(str(item) for item in configured if str(item))


def is_str_mapping(value: object) -> TypeGuard[Mapping[str, object]]:
    """Reports whether `value` is a string-keyed mapping."""
    return _is_mapping(value) and all(isinstance(key, str) for key in value)


def is_str_list(value: object) -> TypeGuard[Sequence[str]]:
    """Reports whether `value` is a list of strings."""
    return is_object_list(value) and all(isinstance(item, str) for item in value)


def is_str_sequence(value: object) -> TypeGuard[Sequence[str]]:
    """Reports whether `value` is a list or tuple of strings."""
    return _is_object_sequence(value) and all(isinstance(item, str) for item in value)


def is_object_list(value: object) -> TypeGuard[Sequence[object]]:
    """Reports whether `value` is a list."""
    return isinstance(value, list)


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    """Reports whether `value` is a mapping with arbitrary entries."""
    return isinstance(value, Mapping)


def _is_object_sequence(value: object) -> TypeGuard[Sequence[object]]:
    """Reports whether `value` is a list or tuple."""
    return isinstance(value, list | tuple)
