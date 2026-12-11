"""Binds checks for python rules."""

from typing import Final

from repostyle.rules._checks import PathRule, RuleTable
from repostyle.rules._violation import (
    RS_ACRONYM_CASING,
    RS_ARGUMENT_MUTATION,
    RS_BANNED_ABBREVIATION,
    RS_BANNED_IMPORT_BY_PATH,
    RS_BOOLEAN_PREFIX_REQUIRED,
    RS_COGNITIVE_COMPLEXITY,
    RS_DEEPLY_NESTED_TYPE,
    RS_DELETED_PARAMETER,
    RS_DISCOURAGED_CLASS_SUFFIX,
    RS_DURATION_AS_TIMEDELTA,
    RS_ELEMENT_ORDER,
    RS_EQ_HASH_PAIRING,
    RS_EXCEPTION_ALIAS,
    RS_FIELD_NAME_DIGEST,
    RS_FILENAME_CONVENTION,
    RS_FINAL_CONSTANT,
    RS_FUTURE_ANNOTATIONS_IMPORT,
    RS_GCP_BARE_IDENTIFIER,
    RS_IMPERATIVE_DOCSTRING_OPENING,
    RS_NO_MAKE_IN_PRODUCTION,
    RS_NO_NEGATED_BOOLEAN,
    RS_NO_PHI_SAFE_EXC_INFO,
    RS_OVER_BROAD_EXCEPT,
    RS_PACKAGE_MODULE_COUNT,
    RS_PORT_NO_IMPLEMENTATION,
    RS_PREDICATE_FUNCTION_NAMING,
    RS_PRIVATE_IMPORT,
    RS_PROTOCOL_OUTSIDE_PORTS,
    RS_RANGE_LEN_REINDEX,
    RS_SOURCE_MODULE_SIZE,
    RS_STDLIB_TYPE_CHECKING_IMPORT,
    RS_TOO_MANY_POSITIONAL_ARGS,
)
from repostyle.rules.idioms.constants import (
    check_final_constant,
)
from repostyle.rules.idioms.digests import (
    check_field_name_digest,
)
from repostyle.rules.idioms.duration import (
    check_duration_as_timedelta,
)
from repostyle.rules.idioms.equality import (
    check_eq_hash_pairing,
)
from repostyle.rules.idioms.error_handling import (
    check_over_broad_except,
)
from repostyle.rules.idioms.future_annotations import check_future_annotations_import
from repostyle.rules.idioms.idioms import (
    check_deleted_parameter,
    check_range_len_reindex,
)
from repostyle.rules.idioms.logging_phi import (
    check_no_phi_safe_with_exc_info,
)
from repostyle.rules.idioms.mutation import (
    check_argument_mutation,
)
from repostyle.rules.idioms.type_checking import check_stdlib_type_checking_import
from repostyle.rules.naming.filenames import (
    check_filename_casing,
    check_filename_extension,
)
from repostyle.rules.naming.naming import (
    check_acronym_casing,
    check_banned_abbreviation,
    check_boolean_prefix_required,
    check_discouraged_class_suffix,
    check_exception_alias,
    check_gcp_bare_identifier,
    check_no_make_in_production,
    check_no_negated_boolean,
    check_predicate_function_naming,
)
from repostyle.rules.prose.docstrings import (
    check_imperative_docstring_opening,
)
from repostyle.rules.records.annotations import (
    check_deeply_nested_type,
)
from repostyle.rules.structure.complexity import (
    check_cognitive_complexity,
)
from repostyle.rules.structure.encapsulation import (
    check_private_import,
)
from repostyle.rules.structure.import_layering import (
    check_banned_import_by_path,
)
from repostyle.rules.structure.layout import (
    check_class_member_order,
    check_module_element_order,
)
from repostyle.rules.structure.module_size import (
    check_source_module_size,
)
from repostyle.rules.structure.package_size import check_package_module_count
from repostyle.rules.structure.ports import (
    check_port_no_implementation,
    check_protocol_outside_ports,
)
from repostyle.rules.structure.signatures import (
    check_too_many_positional_args,
)

RULES: Final[RuleTable] = {
    RS_ACRONYM_CASING: (check_acronym_casing,),
    RS_PORT_NO_IMPLEMENTATION: (check_port_no_implementation,),
    RS_PROTOCOL_OUTSIDE_PORTS: (check_protocol_outside_ports,),
    RS_DURATION_AS_TIMEDELTA: (check_duration_as_timedelta,),
    RS_NO_PHI_SAFE_EXC_INFO: (check_no_phi_safe_with_exc_info,),
    RS_BANNED_ABBREVIATION: (check_banned_abbreviation,),
    RS_DISCOURAGED_CLASS_SUFFIX: (check_discouraged_class_suffix,),
    RS_NO_NEGATED_BOOLEAN: (check_no_negated_boolean,),
    RS_BOOLEAN_PREFIX_REQUIRED: (check_boolean_prefix_required,),
    RS_NO_MAKE_IN_PRODUCTION: (check_no_make_in_production,),
    RS_GCP_BARE_IDENTIFIER: (check_gcp_bare_identifier,),
    RS_COGNITIVE_COMPLEXITY: (check_cognitive_complexity,),
    RS_SOURCE_MODULE_SIZE: (check_source_module_size,),
    RS_PACKAGE_MODULE_COUNT: (PathRule(check_package_module_count),),
    RS_BANNED_IMPORT_BY_PATH: (check_banned_import_by_path,),
    RS_ELEMENT_ORDER: (check_module_element_order, check_class_member_order),
    RS_IMPERATIVE_DOCSTRING_OPENING: (check_imperative_docstring_opening,),
    RS_TOO_MANY_POSITIONAL_ARGS: (check_too_many_positional_args,),
    RS_EXCEPTION_ALIAS: (check_exception_alias,),
    RS_FILENAME_CONVENTION: (
        PathRule(check_filename_extension),
        PathRule(check_filename_casing),
    ),
    RS_DEEPLY_NESTED_TYPE: (check_deeply_nested_type,),
    RS_EQ_HASH_PAIRING: (check_eq_hash_pairing,),
    RS_PREDICATE_FUNCTION_NAMING: (check_predicate_function_naming,),
    RS_RANGE_LEN_REINDEX: (check_range_len_reindex,),
    RS_PRIVATE_IMPORT: (check_private_import,),
    RS_OVER_BROAD_EXCEPT: (check_over_broad_except,),
    RS_FIELD_NAME_DIGEST: (check_field_name_digest,),
    RS_ARGUMENT_MUTATION: (check_argument_mutation,),
    RS_FINAL_CONSTANT: (check_final_constant,),
    RS_DELETED_PARAMETER: (check_deleted_parameter,),
    RS_STDLIB_TYPE_CHECKING_IMPORT: (check_stdlib_type_checking_import,),
    RS_FUTURE_ANNOTATIONS_IMPORT: (check_future_annotations_import,),
}
