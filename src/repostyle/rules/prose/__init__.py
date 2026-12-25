"""Prose rules for comments and docstrings, and the doc-block model."""

from repostyle.rules.prose._doc_blocks import (
    doc_blocks as doc_blocks,
)
from repostyle.rules.prose._javadoc import SegmentedJavadoc as SegmentedJavadoc
from repostyle.rules.prose._javadoc import (
    javadoc_comments as javadoc_comments,
)
from repostyle.rules.prose._javadoc import segment_javadoc as segment_javadoc
from repostyle.rules.prose._javadoc import (
    tag_caption_end as tag_caption_end,
)
from repostyle.rules.prose._prose_analysis import (
    opens_with_lowercase_prose as opens_with_lowercase_prose,
)
from repostyle.rules.prose._prose_units import ProseUnit as ProseUnit
from repostyle.rules.prose._prose_units import (
    field_has_docstring as field_has_docstring,
)
from repostyle.rules.prose._prose_units import (
    has_dataclass_decorator as has_dataclass_decorator,
)
