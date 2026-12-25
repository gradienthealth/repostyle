"""The rule registry mapping ids to check functions, plus `run_rule`."""

from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Final

from repostyle.languages import language_for
from repostyle.rules._checks import RuleTable, invoke_check
from repostyle.rules._documentation_rules import RULES as DOCUMENTATION_RULES
from repostyle.rules._python_rules import RULES as PYTHON_RULES
from repostyle.rules._testing_rules import RULES as TESTING_RULES
from repostyle.rules._violation import (
    RS_ACRONYM_CASING_IN_PROSE,
    RS_ARG_DESCRIBED_IN_PROSE,
    RS_ARGUMENT_MUTATION,
    RS_ASSERTION_LIBRARY,
    RS_BANNER_COMMENT,
    RS_BEHAVIOR_VERIFICATION_ONLY,
    RS_BOOLEAN_PREFIX_REQUIRED,
    RS_BULLET_ITEM_CASING,
    RS_COGNITIVE_COMPLEXITY,
    RS_DEEPLY_NESTED_TYPE,
    RS_DELETED_PARAMETER,
    RS_DISFAVORED_GCP_TERM,
    RS_DOC_SUMMARY_OVERFLOW,
    RS_DOC_VALUE_SIGNAL,
    RS_DOCSTRING_SECTION_ALIAS,
    RS_DOCSTRING_SECTION_ORDER,
    RS_DOUBLE_SPACE_AFTER_PERIOD,
    RS_DUPLICATE_DOCSTRING_SECTION,
    RS_DUPLICATE_TYPE_DEFINITION,
    RS_DUPLICATE_TYPE_NAME,
    RS_ELEMENT_ORDER,
    RS_EMPTY_CATCH_REASON,
    RS_EXCESSIVE_MOCKING,
    RS_FIELD_COMMENT_AS_DOCSTRING,
    RS_FIELD_DESCRIBED_IN_CLASS_DOCSTRING,
    RS_FIELD_NAME_DIGEST,
    RS_FILE_LITERAL_RESTATEMENT,
    RS_FILENAME_CONVENTION,
    RS_FINAL_CONSTANT,
    RS_FORWARDED_COLLABORATOR,
    RS_FUTURE_ANNOTATIONS_IMPORT,
    RS_GCP_BARE_IDENTIFIER,
    RS_GLUED_CODE_SPAN,
    RS_IMPERATIVE_DOCSTRING_OPENING,
    RS_INVALID_DOCSTRING_SECTION,
    RS_LOWERCASE_ENTRY_DESCRIPTION,
    RS_MUTABLE_CONTAINER_EXPOSURE,
    RS_NO_NEGATED_BOOLEAN,
    RS_NONSTANDARD_DASH,
    RS_OVER_BROAD_EXCEPT,
    RS_PACKAGE_MODULE_COUNT,
    RS_PARALLEL_CONSTRUCTION,
    RS_PREDICATE_FUNCTION_NAMING,
    RS_PRIVATE_IMPORT,
    RS_PROTOCOL_OUTSIDE_PORTS,
    RS_RAISE_DESCRIBED_IN_PROSE,
    RS_RAISES_SECTION_INCOMPLETE,
    RS_RANGE_LEN_REINDEX,
    RS_RECORD_COMPONENT_UNDOCUMENTED,
    RS_RECORD_UNPACKED_TO_TUPLE,
    RS_REPEATED_TEST_SETUP,
    RS_RETURN_DESCRIBED_IN_PROSE,
    RS_SHARED_TEST_HELPER,
    RS_SHOULD_BE_PRIVATE,
    RS_SOURCE_MODULE_SIZE,
    RS_STDLIB_TYPE_CHECKING_IMPORT,
    RS_STRING_FILL,
    RS_SUMMARY_COMMENT_AS_DOCSTRING,
    RS_TAG_COMMENT_CONTINUATION_INDENT,
    RS_TEMPORAL_MARKER,
    RS_TERMINAL_PUNCTUATION,
    RS_TEST_MODULE_SIZE,
    RS_TEST_ONLY_NAME,
    RS_TEST_PARAMETRIZATION_CANDIDATE,
    RS_TOO_MANY_POSITIONAL_ARGS,
    RS_UNBACKTICKED_CODE_REFERENCE,
    RS_UNBACKTICKED_SIBLING_SYMBOL,
    Severity,
    Violation,
)
from repostyle.rules.java import RULES as JAVA_RULES
from repostyle.rules.naming.type_definitions import check_duplicate_type_definition
from repostyle.rules.naming.type_names import check_duplicate_type_name
from repostyle.rules.records.containers import check_mutable_container_exposure
from repostyle.rules.records.plumbing import (
    check_forwarded_collaborator,
    check_parallel_construction,
)
from repostyle.rules.records.records import check_record_unpacked_to_tuple
from repostyle.rules.structure.visibility import (
    check_should_be_private,
    check_test_only_name,
)
from repostyle.rules.testing.testing_reuse import (
    check_shared_test_helper,
)
from repostyle.rules.typescript import RULES as TYPESCRIPT_RULES

# A package rule sees every first-party file at once and yields its findings
# keyed by path, rather than the single-file `RuleCheck` contract in `_checks`.
PackageCheck = Callable[[Sequence[tuple[Path, str]]], Iterator[tuple[Path, Violation]]]

RULES: Final[RuleTable] = {
    **PYTHON_RULES,
    **DOCUMENTATION_RULES,
    **TESTING_RULES,
}

# Checks bound to one language, keyed by its `Language.name`. The runner hands
# each only that language's files, so a check here reads its syntax without a
# guard of its own; the checks in RULES see every file and guard themselves.
_LANGUAGE_RULES: dict[str, RuleTable] = {
    "java": JAVA_RULES,
    "typescript": TYPESCRIPT_RULES,
}


# Whole-package rules, run once over every first-party file rather than per
# file. Kept separate from RULES so the single-file contract is unchanged; the
# runner dispatches each through `run_package_rule`.
PACKAGE_RULES: Final[dict[str, tuple[PackageCheck, ...]]] = {
    RS_SHOULD_BE_PRIVATE: (check_should_be_private,),
    RS_SHARED_TEST_HELPER: (check_shared_test_helper,),
    RS_FORWARDED_COLLABORATOR: (check_forwarded_collaborator,),
    RS_PARALLEL_CONSTRUCTION: (check_parallel_construction,),
    RS_DUPLICATE_TYPE_NAME: (check_duplicate_type_name,),
    RS_DUPLICATE_TYPE_DEFINITION: (check_duplicate_type_definition,),
    RS_TEST_ONLY_NAME: (check_test_only_name,),
    RS_RECORD_UNPACKED_TO_TUPLE: (check_record_unpacked_to_tuple,),
    RS_MUTABLE_CONTAINER_EXPOSURE: (check_mutable_container_exposure,),
}

# The package rules a worker runs together. Rules that read the same index of
# the package, which a scan builds once, share a group: RS073, RS074, RS079,
# and RS080 the class index, RS029 and RS077 the visibility index. Each group
# parses the whole package again, so there are only two, balanced to take about
# as long as each other. Every package rule belongs to exactly one group.
PACKAGE_RULE_GROUPS: Final[tuple[frozenset[str], ...]] = (
    frozenset(
        {
            RS_FORWARDED_COLLABORATOR,
            RS_PARALLEL_CONSTRUCTION,
            RS_RECORD_UNPACKED_TO_TUPLE,
            RS_MUTABLE_CONTAINER_EXPOSURE,
            RS_SHARED_TEST_HELPER,
        }
    ),
    frozenset(
        {
            RS_SHOULD_BE_PRIVATE,
            RS_TEST_ONLY_NAME,
            RS_DUPLICATE_TYPE_DEFINITION,
            RS_DUPLICATE_TYPE_NAME,
        }
    ),
)


# An advisory rule -- a threshold, a judgment call, or a newer mechanical check
# still proving out its false-positive rate -- registers Severity.WARNING here
# to emit a non-blocking signal; the settled, low-false-positive rules stay at
# the default ERROR and fail the run.
RULE_SEVERITY: Final[dict[str, Severity]] = {
    RS_COGNITIVE_COMPLEXITY: Severity.WARNING,
    RS_EXCESSIVE_MOCKING: Severity.WARNING,
    RS_BEHAVIOR_VERIFICATION_ONLY: Severity.WARNING,
    RS_FILE_LITERAL_RESTATEMENT: Severity.WARNING,
    RS_TEST_MODULE_SIZE: Severity.WARNING,
    RS_SHARED_TEST_HELPER: Severity.WARNING,
    RS_TEST_PARAMETRIZATION_CANDIDATE: Severity.WARNING,
    RS_REPEATED_TEST_SETUP: Severity.WARNING,
    RS_SOURCE_MODULE_SIZE: Severity.WARNING,
    RS_FORWARDED_COLLABORATOR: Severity.WARNING,
    RS_PARALLEL_CONSTRUCTION: Severity.WARNING,
    RS_DUPLICATE_TYPE_NAME: Severity.WARNING,
    RS_DUPLICATE_TYPE_DEFINITION: Severity.WARNING,
    RS_DOC_VALUE_SIGNAL: Severity.WARNING,
    RS_ELEMENT_ORDER: Severity.WARNING,
    RS_SUMMARY_COMMENT_AS_DOCSTRING: Severity.WARNING,
    RS_FIELD_COMMENT_AS_DOCSTRING: Severity.WARNING,
    RS_NO_NEGATED_BOOLEAN: Severity.WARNING,
    RS_BOOLEAN_PREFIX_REQUIRED: Severity.WARNING,
    RS_TOO_MANY_POSITIONAL_ARGS: Severity.WARNING,
    RS_SHOULD_BE_PRIVATE: Severity.WARNING,
    RS_TEST_ONLY_NAME: Severity.WARNING,
    RS_TERMINAL_PUNCTUATION: Severity.WARNING,
    RS_ARG_DESCRIBED_IN_PROSE: Severity.WARNING,
    RS_FIELD_DESCRIBED_IN_CLASS_DOCSTRING: Severity.WARNING,
    RS_RETURN_DESCRIBED_IN_PROSE: Severity.WARNING,
    RS_FILENAME_CONVENTION: Severity.WARNING,
    RS_IMPERATIVE_DOCSTRING_OPENING: Severity.WARNING,
    RS_DOC_SUMMARY_OVERFLOW: Severity.WARNING,
    RS_UNBACKTICKED_CODE_REFERENCE: Severity.WARNING,
    RS_GLUED_CODE_SPAN: Severity.WARNING,
    RS_TAG_COMMENT_CONTINUATION_INDENT: Severity.WARNING,
    RS_UNBACKTICKED_SIBLING_SYMBOL: Severity.WARNING,
    RS_DEEPLY_NESTED_TYPE: Severity.WARNING,
    RS_RAISE_DESCRIBED_IN_PROSE: Severity.WARNING,
    RS_RAISES_SECTION_INCOMPLETE: Severity.WARNING,
    RS_PREDICATE_FUNCTION_NAMING: Severity.WARNING,
    RS_TEMPORAL_MARKER: Severity.WARNING,
    RS_RANGE_LEN_REINDEX: Severity.WARNING,
    RS_LOWERCASE_ENTRY_DESCRIPTION: Severity.WARNING,
    RS_PRIVATE_IMPORT: Severity.WARNING,
    RS_ACRONYM_CASING_IN_PROSE: Severity.WARNING,
    RS_DISFAVORED_GCP_TERM: Severity.WARNING,
    RS_GCP_BARE_IDENTIFIER: Severity.WARNING,
    RS_OVER_BROAD_EXCEPT: Severity.WARNING,
    RS_BULLET_ITEM_CASING: Severity.WARNING,
    RS_NONSTANDARD_DASH: Severity.WARNING,
    RS_BANNER_COMMENT: Severity.WARNING,
    RS_INVALID_DOCSTRING_SECTION: Severity.WARNING,
    RS_DOCSTRING_SECTION_ORDER: Severity.WARNING,
    RS_DOCSTRING_SECTION_ALIAS: Severity.WARNING,
    RS_DUPLICATE_DOCSTRING_SECTION: Severity.WARNING,
    RS_DOUBLE_SPACE_AFTER_PERIOD: Severity.WARNING,
    RS_RECORD_COMPONENT_UNDOCUMENTED: Severity.WARNING,
    RS_STRING_FILL: Severity.WARNING,
    RS_EMPTY_CATCH_REASON: Severity.WARNING,
    RS_ASSERTION_LIBRARY: Severity.WARNING,
    RS_FIELD_NAME_DIGEST: Severity.WARNING,
    RS_ARGUMENT_MUTATION: Severity.WARNING,
    RS_RECORD_UNPACKED_TO_TUPLE: Severity.WARNING,
    RS_MUTABLE_CONTAINER_EXPOSURE: Severity.WARNING,
    RS_FINAL_CONSTANT: Severity.WARNING,
    RS_DELETED_PARAMETER: Severity.WARNING,
    RS_STDLIB_TYPE_CHECKING_IMPORT: Severity.WARNING,
    RS_PROTOCOL_OUTSIDE_PORTS: Severity.WARNING,
    RS_PACKAGE_MODULE_COUNT: Severity.WARNING,
    RS_FUTURE_ANNOTATIONS_IMPORT: Severity.WARNING,
}


def severity_of(rule_id: str) -> Severity:
    """Returns a rule's severity, defaulting to `ERROR`."""
    return RULE_SEVERITY.get(rule_id, Severity.ERROR)


def run_rule(rule_id: str, path: Path, source: str) -> Iterator[Violation]:
    """Runs a single rule by id over one source, yielding its violations.

    A rule id maps to shared checks, which see every file and guard themselves,
    and to the checks `_LANGUAGE_RULES` binds to the file's language, which see
    only that language's files. RS005, for one, runs both a markdown and a
    Python-docstring backtick check, and RS001 adds a Java check for a Java
    file.
    """
    for check in RULES.get(rule_id, ()):
        yield from invoke_check(check, path, source)
    language = language_for(path)
    if language is None:
        return
    for check in _LANGUAGE_RULES.get(language.name, {}).get(rule_id, ()):
        yield from invoke_check(check, path, source)


def run_package_rule(
    rule_id: str, files: Sequence[tuple[Path, str]]
) -> Iterator[tuple[Path, Violation]]:
    """Runs a whole-package rule by id over every first-party file."""
    for check in PACKAGE_RULES.get(rule_id, ()):
        yield from check(files)


ALL_RULE_IDS: Final[frozenset[str]] = (
    frozenset(RULES)
    | frozenset(PACKAGE_RULES)
    | frozenset(rule for table in _LANGUAGE_RULES.values() for rule in table)
)
