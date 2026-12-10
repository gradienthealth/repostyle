"""Prose rules for comments and docstrings, and the doc-block model they share.

The package re-exports the doc-block, prose-unit, and Javadoc model that the
fill, contract, and Java rules build on.
"""

from repostyle.rules.prose._doc_blocks import (
    internal_doc_blocks as internal_doc_blocks,
)
from repostyle.rules.prose._javadoc import InternalJavadoc as InternalJavadoc
from repostyle.rules.prose._javadoc import internal_javadoc as internal_javadoc
from repostyle.rules.prose._javadoc import (
    internal_javadoc_comments as internal_javadoc_comments,
)
from repostyle.rules.prose._javadoc import (
    internal_tag_caption_end as internal_tag_caption_end,
)
from repostyle.rules.prose._prose_units import InternalProseUnit as InternalProseUnit
from repostyle.rules.prose._prose_units import (
    internal_field_has_docstring as internal_field_has_docstring,
)
from repostyle.rules.prose._prose_units import (
    internal_has_dataclass_decorator as internal_has_dataclass_decorator,
)
