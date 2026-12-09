"""Auto-fix function re-exports for `repostyle.rules`."""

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

__all__ = [
    "fix_acronym_casing_in_comments",
    "fix_acronym_casing_in_docstrings",
    "fix_comment_terminal_punctuation",
    "fix_disfavored_gcp_term_in_comments",
    "fix_disfavored_gcp_term_in_docstrings",
    "fix_doc_fill",
    "fix_docstring_section_alias",
    "fix_docstring_terminal_punctuation",
    "fix_double_backticks",
    "fix_double_space_in_comments",
    "fix_double_space_in_docstrings",
    "fix_final_constant",
    "fix_javadoc_tag_punctuation",
    "fix_nonstandard_dash_in_comments",
    "fix_nonstandard_dash_in_docstrings",
    "fix_string_fill",
]
