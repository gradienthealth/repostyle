"""Imperative verb data used by the docstring summary rule."""

import tomllib
from importlib.resources import files
from typing import Final


def _load_verbs() -> tuple[str, ...]:
    """Loads the bundled imperative-verb vocabulary."""
    resource = files("repostyle.rules").joinpath("imperative-verbs.toml")
    with resource.open("rb") as vocabulary_file:
        value = tomllib.load(vocabulary_file).get("verbs")
    if not isinstance(value, list) or not all(isinstance(verb, str) for verb in value):
        message = "imperative verb vocabulary must contain a string array"
        raise TypeError(message)
    if len(value) != len(set(value)):
        message = "imperative verb vocabulary contains duplicates"
        raise ValueError(message)
    return tuple(value)


IMPERATIVE_VERBS: Final = _load_verbs()
_IRREGULAR_CONJUGATIONS: dict[str, str] = {"Have": "Has"}
_ES_CONJUGATION_SUFFIXES = ("s", "x", "z", "ch", "sh", "o")
