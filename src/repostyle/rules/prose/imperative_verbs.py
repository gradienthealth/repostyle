"""RS034's imperative-verb vocabulary and conjugation.

Kept separate from the docstring-form checks in `docstrings.py`: this data
(which bare-infinitive verbs to recognize, and how each conjugates) is a
distinct "vocabulary" concern from the AST-walking check that consumes it, and
this module's own top-level `IMPERATIVE_VERB_CONJUGATIONS` needs `conjugate`
defined above it, a constraint the `_effective_conjugations` in `docstrings.py`
(which also calls `conjugate`) cannot satisfy from within the same file without
an ordering conflict.
"""

from __future__ import annotations

import re
from typing import Final

from repostyle.rules.prose._imperative_data import (
    ES_CONJUGATION_SUFFIXES,
    IRREGULAR_CONJUGATIONS,
)
from repostyle.rules.prose._imperative_data import (
    IMPERATIVE_VERBS as IMPERATIVE_VERBS,
)


def conjugate(verb: str) -> str:
    """Conjugates a bare-infinitive `verb` to third-person singular."""
    if verb in IRREGULAR_CONJUGATIONS:
        return IRREGULAR_CONJUGATIONS[verb]
    if verb.endswith(ES_CONJUGATION_SUFFIXES):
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
