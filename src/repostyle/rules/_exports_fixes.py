"""Auto-fix function re-exports for `repostyle.rules`."""

from repostyle.rules.comments import (
    fix_acronym_casing_in_comments as fix_acronym_casing_in_comments,
)
from repostyle.rules.comments import (
    fix_comment_terminal_punctuation as fix_comment_terminal_punctuation,
)
from repostyle.rules.comments import (
    fix_disfavored_gcp_term_in_comments as fix_disfavored_gcp_term_in_comments,
)
from repostyle.rules.comments import (
    fix_nonstandard_dash_in_comments as fix_nonstandard_dash_in_comments,
)
from repostyle.rules.constants import fix_final_constant as fix_final_constant
from repostyle.rules.doc_fill import (
    fix_doc_fill as fix_doc_fill,
)
from repostyle.rules.doc_fill import (
    fix_double_space_in_comments as fix_double_space_in_comments,
)
from repostyle.rules.doc_fill import (
    fix_double_space_in_docstrings as fix_double_space_in_docstrings,
)
from repostyle.rules.doc_fill import (
    fix_string_fill as fix_string_fill,
)
from repostyle.rules.docstrings import (
    fix_acronym_casing_in_docstrings as fix_acronym_casing_in_docstrings,
)
from repostyle.rules.docstrings import (
    fix_disfavored_gcp_term_in_docstrings as fix_disfavored_gcp_term_in_docstrings,
)
from repostyle.rules.docstrings import (
    fix_docstring_section_alias as fix_docstring_section_alias,
)
from repostyle.rules.docstrings import (
    fix_docstring_terminal_punctuation as fix_docstring_terminal_punctuation,
)
from repostyle.rules.docstrings import (
    fix_double_backticks as fix_double_backticks,
)
from repostyle.rules.docstrings import (
    fix_nonstandard_dash_in_docstrings as fix_nonstandard_dash_in_docstrings,
)
from repostyle.rules.java import (
    fix_javadoc_tag_punctuation as fix_javadoc_tag_punctuation,
)
from repostyle.rules.type_checking import (
    fix_stdlib_type_checking_import as fix_stdlib_type_checking_import,
)
