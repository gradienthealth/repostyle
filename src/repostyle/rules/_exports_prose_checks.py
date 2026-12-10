"""Documentation and comment rule check re-exports for `repostyle.rules`."""

from repostyle.rules.contracts.doc_value import (
    check_arg_described_in_prose as check_arg_described_in_prose,
)
from repostyle.rules.contracts.doc_value import (
    check_doc_value_signal as check_doc_value_signal,
)
from repostyle.rules.contracts.doc_value import (
    check_field_described_in_class_docstring as check_field_described_in_class_docstring,
)
from repostyle.rules.contracts.doc_value import (
    check_raise_described_in_prose as check_raise_described_in_prose,
)
from repostyle.rules.contracts.doc_value import (
    check_raises_section_incomplete as check_raises_section_incomplete,
)
from repostyle.rules.contracts.doc_value import (
    check_return_described_in_prose as check_return_described_in_prose,
)
from repostyle.rules.fill.doc_fill import (
    check_doc_fill as check_doc_fill,
)
from repostyle.rules.fill.doc_fill import (
    check_doc_summary_overflow as check_doc_summary_overflow,
)
from repostyle.rules.fill.doc_fill import (
    check_double_space_after_period as check_double_space_after_period,
)
from repostyle.rules.fill.doc_fill import (
    check_string_fill as check_string_fill,
)
from repostyle.rules.prose.comments import (
    check_acronym_casing_in_comments as check_acronym_casing_in_comments,
)
from repostyle.rules.prose.comments import (
    check_banner_comment as check_banner_comment,
)
from repostyle.rules.prose.comments import (
    check_comment_tag_format as check_comment_tag_format,
)
from repostyle.rules.prose.comments import (
    check_comment_temporal_markers as check_comment_temporal_markers,
)
from repostyle.rules.prose.comments import (
    check_comment_terminal_punctuation as check_comment_terminal_punctuation,
)
from repostyle.rules.prose.comments import (
    check_disfavored_gcp_term_in_comments as check_disfavored_gcp_term_in_comments,
)
from repostyle.rules.prose.comments import (
    check_nonstandard_dash_in_comments as check_nonstandard_dash_in_comments,
)
from repostyle.rules.prose.comments import (
    check_tag_comment_continuation_indent as check_tag_comment_continuation_indent,
)
from repostyle.rules.prose.docstrings import (
    check_acronym_casing_in_docstrings as check_acronym_casing_in_docstrings,
)
from repostyle.rules.prose.docstrings import (
    check_bullet_item_casing as check_bullet_item_casing,
)
from repostyle.rules.prose.docstrings import (
    check_bullet_item_casing_in_comments as check_bullet_item_casing_in_comments,
)
from repostyle.rules.prose.docstrings import (
    check_disfavored_gcp_term_in_docstrings as check_disfavored_gcp_term_in_docstrings,
)
from repostyle.rules.prose.docstrings import (
    check_docstring_section_alias as check_docstring_section_alias,
)
from repostyle.rules.prose.docstrings import (
    check_docstring_section_order as check_docstring_section_order,
)
from repostyle.rules.prose.docstrings import (
    check_docstring_temporal_markers as check_docstring_temporal_markers,
)
from repostyle.rules.prose.docstrings import (
    check_docstring_terminal_punctuation as check_docstring_terminal_punctuation,
)
from repostyle.rules.prose.docstrings import (
    check_duplicate_docstring_section as check_duplicate_docstring_section,
)
from repostyle.rules.prose.docstrings import (
    check_field_comment_as_docstring as check_field_comment_as_docstring,
)
from repostyle.rules.prose.docstrings import (
    check_filler_docstring_opening as check_filler_docstring_opening,
)
from repostyle.rules.prose.docstrings import (
    check_glued_code_span_in_comments as check_glued_code_span_in_comments,
)
from repostyle.rules.prose.docstrings import (
    check_glued_code_span_in_docstrings as check_glued_code_span_in_docstrings,
)
from repostyle.rules.prose.docstrings import (
    check_glued_code_span_in_md as check_glued_code_span_in_md,
)
from repostyle.rules.prose.docstrings import (
    check_imperative_docstring_opening as check_imperative_docstring_opening,
)
from repostyle.rules.prose.docstrings import (
    check_inline_numbered_list as check_inline_numbered_list,
)
from repostyle.rules.prose.docstrings import (
    check_invalid_docstring_section as check_invalid_docstring_section,
)
from repostyle.rules.prose.docstrings import (
    check_lowercase_entry_description as check_lowercase_entry_description,
)
from repostyle.rules.prose.docstrings import (
    check_no_attributes_block as check_no_attributes_block,
)
from repostyle.rules.prose.docstrings import (
    check_no_double_backticks_in_docstrings as check_no_double_backticks_in_docstrings,
)
from repostyle.rules.prose.docstrings import (
    check_no_double_backticks_in_md as check_no_double_backticks_in_md,
)
from repostyle.rules.prose.docstrings import (
    check_nonstandard_dash_in_docstrings as check_nonstandard_dash_in_docstrings,
)
from repostyle.rules.prose.docstrings import (
    check_summary_comment_as_docstring as check_summary_comment_as_docstring,
)
from repostyle.rules.prose.docstrings import (
    check_unbackticked_code_reference as check_unbackticked_code_reference,
)
from repostyle.rules.prose.docstrings import (
    check_unbackticked_sibling_symbol as check_unbackticked_sibling_symbol,
)
from repostyle.rules.prose.docstrings import (
    check_unbackticked_sibling_symbol_in_comments as check_unbackticked_sibling_symbol_in_comments,
)
