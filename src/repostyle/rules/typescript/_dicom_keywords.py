"""DICOM attribute keywords, whose spelling the standard fixes."""

import re
from functools import cache
from importlib.resources import files


def without_dicom_keywords(name: str) -> str:
    """Replaces each DICOM keyword in a camel-case name with a plain word.

    A keyword counts as the standard writes it (`StudyInstanceUID`), in camel
    case at the start of a name (`studyInstanceUID`, `sopInstanceUID`), and in
    the plural.
    """
    return _keyword_pattern().sub("Keyword", name)


@cache
def _keyword_pattern() -> re.Pattern[str]:
    # The PS3.6 keywords that contain an acronym, retired ones included. Those
    # all in capitals (`UID`) are left out, since they are not attribute names
    # once other words surround them.
    resource = files("repostyle.rules.typescript").joinpath("dicom-keywords.txt")
    keywords = resource.read_text(encoding="utf-8").split()
    # An alternation takes its first match, so a longer keyword comes first
    keywords.sort(key=len, reverse=True)
    camel_case = "|".join(map(_camel_case, keywords))
    return re.compile(
        rf"(?:(?<![A-Z])(?:{'|'.join(keywords)})|(?<![A-Za-z0-9])(?:{camel_case}))"
        + r"s?(?![a-z]|[A-Z](?![a-z]))"
    )


def _camel_case(keyword: str) -> str:
    return _FIRST_WORD_PATTERN.sub(lambda match: match.group().lower(), keyword)


_FIRST_WORD_PATTERN = re.compile("^(?:[A-Z]+(?![a-z])|[A-Z])")
