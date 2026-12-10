"""Contract rules: docstrings that explain a callable's or record's values.

The package re-exports the doc-value thresholds and parameter analysis that the
Java rules share.
"""

from repostyle.rules.contracts._doc_value_analysis import (
    DOC_VALUE_COMPLEXITY_FLOOR as DOC_VALUE_COMPLEXITY_FLOOR,
)
from repostyle.rules.contracts._doc_value_analysis import (
    internal_describes_param_as_subject as internal_describes_param_as_subject,
)
