"""Imperative verb data used by the docstring summary rule."""

import tomllib
from collections.abc import Mapping
from importlib.resources import files
from typing import Final

from repostyle._config_values import is_object_list


def _load_verbs() -> tuple[str, ...]:
    """Loads the bundled imperative-verb vocabulary."""
    resource = files("repostyle.rules.prose").joinpath("imperative-verbs.toml")
    with resource.open("rb") as vocabulary_file:
        value = tomllib.load(vocabulary_file).get("verbs")
    if not is_object_list(value):
        message = "imperative verb vocabulary must contain a string array"
        raise TypeError(message)
    verbs: list[str] = []
    for verb in value:
        if not isinstance(verb, str):
            message = "imperative verb vocabulary must contain a string array"
            raise TypeError(message)
        verbs.append(verb)
    if len(verbs) != len(set(verbs)):
        message = "imperative verb vocabulary contains duplicates"
        raise ValueError(message)
    return tuple(verbs)


IMPERATIVE_VERBS: Final = _load_verbs()
IRREGULAR_CONJUGATIONS: Final[Mapping[str, str]] = {"Have": "Has"}
ES_CONJUGATION_SUFFIXES: Final = ("s", "x", "z", "ch", "sh", "o")
