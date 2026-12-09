"""The `--fix` rewriters, in the order the runner applies them."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Final

from repostyle.rules._violation import (
    RS_ACRONYM_CASING_IN_PROSE,
    RS_DISFAVORED_GCP_TERM,
    RS_DOC_FILL,
    RS_DOCSTRING_SECTION_ALIAS,
    RS_DOUBLE_SPACE_AFTER_PERIOD,
    RS_FINAL_CONSTANT,
    RS_NO_DOUBLE_BACKTICKS,
    RS_NONSTANDARD_DASH,
    RS_STDLIB_TYPE_CHECKING_IMPORT,
    RS_STRING_FILL,
    RS_TERMINAL_PUNCTUATION,
)
from repostyle.rules.comments import (
    fix_acronym_casing_in_comments,
    fix_comment_terminal_punctuation,
    fix_disfavored_gcp_term_in_comments,
    fix_nonstandard_dash_in_comments,
)
from repostyle.rules.constants import fix_final_constant
from repostyle.rules.doc_fill import (
    fix_doc_fill,
    fix_double_space_in_comments,
    fix_double_space_in_docstrings,
    fix_string_fill,
)
from repostyle.rules.docstrings import (
    fix_acronym_casing_in_docstrings,
    fix_disfavored_gcp_term_in_docstrings,
    fix_docstring_section_alias,
    fix_docstring_terminal_punctuation,
    fix_double_backticks,
    fix_nonstandard_dash_in_docstrings,
)
from repostyle.rules.java import fix_javadoc_tag_punctuation
from repostyle.rules.type_checking import fix_stdlib_type_checking_import

# Each fixer rewrites one rule's findings, taking `(path, source,
# skip_lines)` and returning the rewritten source. They run in this
# order so the surface edits (backticks, dashes, terminal punctuation)
# settle before the reflow rewraps the corrected prose -- a dash rewrite
# changes line length, so the reflow must run after it; each re-parses
# the source it is handed, so chaining their edits is safe.
Fixer = Callable[[Path, str, frozenset[int]], str]
FIXERS: Final[tuple[tuple[str, Fixer], ...]] = (
    (RS_FINAL_CONSTANT, fix_final_constant),
    (RS_STDLIB_TYPE_CHECKING_IMPORT, fix_stdlib_type_checking_import),
    (RS_NO_DOUBLE_BACKTICKS, fix_double_backticks),
    (RS_DOCSTRING_SECTION_ALIAS, fix_docstring_section_alias),
    (RS_ACRONYM_CASING_IN_PROSE, fix_acronym_casing_in_docstrings),
    (RS_ACRONYM_CASING_IN_PROSE, fix_acronym_casing_in_comments),
    (RS_DISFAVORED_GCP_TERM, fix_disfavored_gcp_term_in_docstrings),
    (RS_DISFAVORED_GCP_TERM, fix_disfavored_gcp_term_in_comments),
    (RS_NONSTANDARD_DASH, fix_nonstandard_dash_in_docstrings),
    (RS_NONSTANDARD_DASH, fix_nonstandard_dash_in_comments),
    (RS_TERMINAL_PUNCTUATION, fix_docstring_terminal_punctuation),
    (RS_TERMINAL_PUNCTUATION, fix_comment_terminal_punctuation),
    (RS_TERMINAL_PUNCTUATION, fix_javadoc_tag_punctuation),
    (RS_DOUBLE_SPACE_AFTER_PERIOD, fix_double_space_in_docstrings),
    (RS_DOUBLE_SPACE_AFTER_PERIOD, fix_double_space_in_comments),
    (RS_DOC_FILL, fix_doc_fill),
    (RS_STRING_FILL, fix_string_fill),
)

# The rules `repostyle --fix` rewrites in place. The single source both the
# runner's fix path and the `explain` card's fixable line consult, so a card
# never promises a fix the runner does not perform.
FIXABLE_RULES: Final[frozenset[str]] = frozenset(rule_id for rule_id, _ in FIXERS)
