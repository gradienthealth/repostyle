"""TypeScript implementations of the rules, bound to TypeScript files alone.

A rule id names one concern in every language, and each language's convention
decides what satisfies it. The registry hands these checks only TypeScript and
TSX files, so they carry no suffix guard of their own.
"""

from typing import Final

from repostyle.rules._checks import RuleTable
from repostyle.rules._violation import (
    RS_ACRONYM_CASING,
    RS_BANNED_ABBREVIATION,
    RS_LOWERCASE_ENTRY_DESCRIPTION,
    RS_SLEEPY_TEST,
    RS_SUMMARY_COMMENT_AS_DOCSTRING,
    RS_TERMINAL_PUNCTUATION,
)
from repostyle.rules.typescript._documentation import (
    check_jsdoc_tag_casing,
    check_jsdoc_tag_punctuation,
    check_typescript_export_comment,
)
from repostyle.rules.typescript._naming import (
    check_typescript_acronym_as_word,
    check_typescript_banned_abbreviation,
)
from repostyle.rules.typescript._testing import check_typescript_sleepy_test

RULES: Final[RuleTable] = {
    RS_ACRONYM_CASING: (check_typescript_acronym_as_word,),
    RS_BANNED_ABBREVIATION: (check_typescript_banned_abbreviation,),
    RS_SLEEPY_TEST: (check_typescript_sleepy_test,),
    RS_SUMMARY_COMMENT_AS_DOCSTRING: (check_typescript_export_comment,),
    RS_TERMINAL_PUNCTUATION: (check_jsdoc_tag_punctuation,),
    RS_LOWERCASE_ENTRY_DESCRIPTION: (check_jsdoc_tag_casing,),
}

__all__ = [
    "RULES",
    "check_jsdoc_tag_casing",
    "check_jsdoc_tag_punctuation",
    "check_typescript_acronym_as_word",
    "check_typescript_banned_abbreviation",
    "check_typescript_export_comment",
    "check_typescript_sleepy_test",
]
