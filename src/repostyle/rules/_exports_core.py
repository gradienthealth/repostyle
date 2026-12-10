"""Core API, catalog, registry, and fixer re-exports for `repostyle.rules`."""

from repostyle.rules._catalog import ABBREVIATION_EXPANSIONS as ABBREVIATION_EXPANSIONS
from repostyle.rules._catalog import RULE_DOCS as RULE_DOCS
from repostyle.rules._catalog import Example as Example
from repostyle.rules._catalog import RuleDoc as RuleDoc
from repostyle.rules._catalog import has_guidance as has_guidance
from repostyle.rules._catalog import rule_doc as rule_doc
from repostyle.rules._fixers import FIXABLE_RULES as FIXABLE_RULES
from repostyle.rules._fixers import FIXERS as FIXERS
from repostyle.rules._registry import ALL_RULE_IDS as ALL_RULE_IDS
from repostyle.rules._registry import PACKAGE_RULE_GROUPS as PACKAGE_RULE_GROUPS
from repostyle.rules._registry import PACKAGE_RULES as PACKAGE_RULES
from repostyle.rules._registry import RULE_SEVERITY as RULE_SEVERITY
from repostyle.rules._registry import RULES as RULES
from repostyle.rules._registry import run_package_rule as run_package_rule
from repostyle.rules._registry import run_rule as run_rule
from repostyle.rules._registry import severity_of as severity_of
from repostyle.rules._violation import Severity as Severity
from repostyle.rules._violation import Violation as Violation
from repostyle.rules.fill.doc_fill import DOC_FILL_COLUMNS as DOC_FILL_COLUMNS
from repostyle.rules.fill.doc_fill import (
    fix_doc_fill as fix_doc_fill,
)
from repostyle.rules.fill.doc_fill import (
    fix_double_space_in_comments as fix_double_space_in_comments,
)
from repostyle.rules.fill.doc_fill import (
    fix_double_space_in_docstrings as fix_double_space_in_docstrings,
)
from repostyle.rules.fill.doc_fill import (
    fix_string_fill as fix_string_fill,
)
from repostyle.rules.idioms.constants import fix_final_constant as fix_final_constant
from repostyle.rules.java import ASSERTION_LIBRARIES as ASSERTION_LIBRARIES
from repostyle.rules.java import (
    fix_javadoc_tag_punctuation as fix_javadoc_tag_punctuation,
)
from repostyle.rules.prose.comments import (
    fix_acronym_casing_in_comments as fix_acronym_casing_in_comments,
)
from repostyle.rules.prose.comments import (
    fix_comment_terminal_punctuation as fix_comment_terminal_punctuation,
)
from repostyle.rules.prose.comments import (
    fix_disfavored_gcp_term_in_comments as fix_disfavored_gcp_term_in_comments,
)
from repostyle.rules.prose.comments import (
    fix_nonstandard_dash_in_comments as fix_nonstandard_dash_in_comments,
)
from repostyle.rules.prose.docstrings import (
    fix_acronym_casing_in_docstrings as fix_acronym_casing_in_docstrings,
)
from repostyle.rules.prose.docstrings import (
    fix_disfavored_gcp_term_in_docstrings as fix_disfavored_gcp_term_in_docstrings,
)
from repostyle.rules.prose.docstrings import (
    fix_docstring_section_alias as fix_docstring_section_alias,
)
from repostyle.rules.prose.docstrings import (
    fix_docstring_terminal_punctuation as fix_docstring_terminal_punctuation,
)
from repostyle.rules.prose.docstrings import (
    fix_double_backticks as fix_double_backticks,
)
from repostyle.rules.prose.docstrings import (
    fix_nonstandard_dash_in_docstrings as fix_nonstandard_dash_in_docstrings,
)
