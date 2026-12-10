"""RS034's imperative-verb vocabulary and conjugation.

The vocabulary loads from the bundled `imperative-verbs.toml` at import time.
"""

from __future__ import annotations

import re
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
_IRREGULAR_CONJUGATIONS: Final[Mapping[str, str]] = {"Have": "Has"}
_ES_CONJUGATION_SUFFIXES: Final = ("s", "x", "z", "ch", "sh", "o")


def conjugate(verb: str) -> str:
    """Conjugates a bare-infinitive `verb` to third-person singular."""
    if verb in _IRREGULAR_CONJUGATIONS:
        return _IRREGULAR_CONJUGATIONS[verb]
    if verb.endswith(_ES_CONJUGATION_SUFFIXES):
        return f"{verb}es"
    if len(verb) > 1 and verb.endswith("y") and verb[-2].lower() not in "aeiou":
        return f"{verb[:-1]}ies"
    return f"{verb}s"


IMPERATIVE_VERB_CONJUGATIONS: Final[dict[str, str]] = {
    verb: conjugate(verb) for verb in IMPERATIVE_VERBS
}
IMPERATIVE_OPENING_PATTERN: Final = re.compile(
    r"^(" + "|".join(IMPERATIVE_VERB_CONJUGATIONS) + r")\b"
)
