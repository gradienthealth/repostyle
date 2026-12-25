"""Rule check re-exports for `repostyle.rules`.

Covers the documentation, comment, code, naming, testing, and Java checks.
"""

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
from repostyle.rules.idioms.constants import (
    check_final_constant as check_final_constant,
)
from repostyle.rules.idioms.digests import (
    check_field_name_digest as check_field_name_digest,
)
from repostyle.rules.idioms.duration import (
    check_duration_as_timedelta as check_duration_as_timedelta,
)
from repostyle.rules.idioms.equality import (
    check_eq_hash_pairing as check_eq_hash_pairing,
)
from repostyle.rules.idioms.error_handling import (
    check_over_broad_except as check_over_broad_except,
)
from repostyle.rules.idioms.future_annotations import (
    check_future_annotations_import as check_future_annotations_import,
)
from repostyle.rules.idioms.idioms import (
    check_deleted_parameter as check_deleted_parameter,
)
from repostyle.rules.idioms.idioms import (
    check_range_len_reindex as check_range_len_reindex,
)
from repostyle.rules.idioms.logging_phi import (
    check_no_phi_safe_with_exc_info as check_no_phi_safe_with_exc_info,
)
from repostyle.rules.idioms.mutation import (
    check_argument_mutation as check_argument_mutation,
)
from repostyle.rules.idioms.type_checking import (
    check_stdlib_type_checking_import as check_stdlib_type_checking_import,
)
from repostyle.rules.java import (
    check_empty_catch_reason as check_empty_catch_reason,
)
from repostyle.rules.java import (
    check_java_acronym_as_word as check_java_acronym_as_word,
)
from repostyle.rules.java import (
    check_java_assertion_library as check_java_assertion_library,
)
from repostyle.rules.java import (
    check_java_banned_abbreviation as check_java_banned_abbreviation,
)
from repostyle.rules.java import (
    check_java_cognitive_complexity as check_java_cognitive_complexity,
)
from repostyle.rules.java import (
    check_java_conditional_test_logic as check_java_conditional_test_logic,
)
from repostyle.rules.java import (
    check_java_discouraged_class_suffix as check_java_discouraged_class_suffix,
)
from repostyle.rules.java import (
    check_java_doc_value_signal as check_java_doc_value_signal,
)
from repostyle.rules.java import (
    check_java_duration_constant as check_java_duration_constant,
)
from repostyle.rules.java import (
    check_java_no_mock_library as check_java_no_mock_library,
)
from repostyle.rules.java import (
    check_java_param_described_in_prose as check_java_param_described_in_prose,
)
from repostyle.rules.java import (
    check_java_sleepy_test as check_java_sleepy_test,
)
from repostyle.rules.java import (
    check_java_test_naming as check_java_test_naming,
)
from repostyle.rules.java import (
    check_java_too_many_parameters as check_java_too_many_parameters,
)
from repostyle.rules.java import (
    check_javadoc_tag_casing as check_javadoc_tag_casing,
)
from repostyle.rules.java import (
    check_javadoc_tag_punctuation as check_javadoc_tag_punctuation,
)
from repostyle.rules.java import (
    check_record_component_tags as check_record_component_tags,
)
from repostyle.rules.naming.filenames import (
    check_filename_casing as check_filename_casing,
)
from repostyle.rules.naming.filenames import (
    check_filename_extension as check_filename_extension,
)
from repostyle.rules.naming.naming import (
    check_acronym_casing as check_acronym_casing,
)
from repostyle.rules.naming.naming import (
    check_banned_abbreviation as check_banned_abbreviation,
)
from repostyle.rules.naming.naming import (
    check_boolean_prefix_required as check_boolean_prefix_required,
)
from repostyle.rules.naming.naming import (
    check_discouraged_class_suffix as check_discouraged_class_suffix,
)
from repostyle.rules.naming.naming import (
    check_exception_alias as check_exception_alias,
)
from repostyle.rules.naming.naming import (
    check_gcp_bare_identifier as check_gcp_bare_identifier,
)
from repostyle.rules.naming.naming import (
    check_no_make_in_production as check_no_make_in_production,
)
from repostyle.rules.naming.naming import (
    check_no_negated_boolean as check_no_negated_boolean,
)
from repostyle.rules.naming.naming import (
    check_predicate_function_naming as check_predicate_function_naming,
)
from repostyle.rules.naming.type_definitions import (
    check_duplicate_type_definition as check_duplicate_type_definition,
)
from repostyle.rules.naming.type_names import (
    check_duplicate_type_name as check_duplicate_type_name,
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
from repostyle.rules.records.annotations import (
    check_deeply_nested_type as check_deeply_nested_type,
)
from repostyle.rules.records.containers import (
    check_mutable_container_exposure as check_mutable_container_exposure,
)
from repostyle.rules.records.plumbing import (
    check_forwarded_collaborator as check_forwarded_collaborator,
)
from repostyle.rules.records.plumbing import (
    check_parallel_construction as check_parallel_construction,
)
from repostyle.rules.records.records import (
    check_record_unpacked_to_tuple as check_record_unpacked_to_tuple,
)
from repostyle.rules.structure.complexity import (
    check_cognitive_complexity as check_cognitive_complexity,
)
from repostyle.rules.structure.encapsulation import (
    check_private_import as check_private_import,
)
from repostyle.rules.structure.import_layering import (
    check_banned_import_by_path as check_banned_import_by_path,
)
from repostyle.rules.structure.layout import (
    check_class_member_order as check_class_member_order,
)
from repostyle.rules.structure.layout import (
    check_module_element_order as check_module_element_order,
)
from repostyle.rules.structure.module_size import (
    check_source_module_size as check_source_module_size,
)
from repostyle.rules.structure.module_size import (
    check_test_module_size as check_test_module_size,
)
from repostyle.rules.structure.package_size import (
    check_package_module_count as check_package_module_count,
)
from repostyle.rules.structure.ports import (
    check_port_no_implementation as check_port_no_implementation,
)
from repostyle.rules.structure.ports import (
    check_protocol_outside_ports as check_protocol_outside_ports,
)
from repostyle.rules.structure.signatures import (
    check_too_many_positional_args as check_too_many_positional_args,
)
from repostyle.rules.structure.visibility import (
    check_should_be_private as check_should_be_private,
)
from repostyle.rules.structure.visibility import (
    check_test_only_name as check_test_only_name,
)
from repostyle.rules.testing.file_assertions import (
    check_file_literal_restatement as check_file_literal_restatement,
)
from repostyle.rules.testing.mocks import (
    check_behavior_verification_only as check_behavior_verification_only,
)
from repostyle.rules.testing.mocks import (
    check_excessive_mocking as check_excessive_mocking,
)
from repostyle.rules.testing.mocks import (
    check_no_mock_patch as check_no_mock_patch,
)
from repostyle.rules.testing.test_control_flow import (
    check_conditional_test_logic as check_conditional_test_logic,
)
from repostyle.rules.testing.test_control_flow import (
    check_sleepy_test as check_sleepy_test,
)
from repostyle.rules.testing.test_naming import check_test_naming as check_test_naming
from repostyle.rules.testing.testing_reuse import (
    check_repeated_test_setup as check_repeated_test_setup,
)
from repostyle.rules.testing.testing_reuse import (
    check_shared_test_helper as check_shared_test_helper,
)
from repostyle.rules.testing.testing_reuse import (
    check_test_parametrization_candidate as check_test_parametrization_candidate,
)
from repostyle.rules.typescript import (
    check_jsdoc_tag_casing as check_jsdoc_tag_casing,
)
from repostyle.rules.typescript import (
    check_jsdoc_tag_punctuation as check_jsdoc_tag_punctuation,
)
from repostyle.rules.typescript import (
    check_typescript_acronym_as_word as check_typescript_acronym_as_word,
)
from repostyle.rules.typescript import (
    check_typescript_banned_abbreviation as check_typescript_banned_abbreviation,
)
from repostyle.rules.typescript import (
    check_typescript_export_comment as check_typescript_export_comment,
)
from repostyle.rules.typescript import (
    check_typescript_sleepy_test as check_typescript_sleepy_test,
)
