"""Typed readers and runtime guards for configuration and JSON values."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TypeGuard


def string_list(table: Mapping[str, object], key: str) -> tuple[str, ...]:
    """Returns the nonempty strings configured under `key`."""
    configured = table.get(key, ())
    if isinstance(configured, str):
        configured = (configured,)
    if not is_object_sequence(configured):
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
    return is_object_sequence(value) and all(isinstance(item, str) for item in value)


def is_object_list(value: object) -> TypeGuard[Sequence[object]]:
    """Reports whether `value` is a list."""
    return isinstance(value, list)


def is_object_sequence(value: object) -> TypeGuard[Sequence[object]]:
    """Reports whether `value` is a list or tuple."""
    return isinstance(value, list | tuple)


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    """Reports whether `value` is a mapping with arbitrary entries."""
    return isinstance(value, Mapping)
