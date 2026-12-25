"""DICOM attribute keywords, whose spelling the standard fixes."""

import re
from functools import cache
from importlib.resources import files


def without_dicom_keywords(name: str) -> str:
    """Replaces each DICOM keyword in a camel-case name with a plain word.

    Finds a keyword, singular or plural, as the standard writes it
    (`StudyInstanceUID`), or in camel case (`sopInstanceUID`) where a name or
    an underscore-separated part of one starts. Misses a keyword whose capitals
    run into another word's (`patientIDURL`).
    """
    return _keyword_pattern().sub("Keyword", name)


@cache
def _keyword_pattern() -> re.Pattern[str]:
    # The keywords in DICOM PS3.6 that contain an acronym, retired ones
    # included, except those all in capitals (`UID`).
    resource = files("repostyle.rules.typescript").joinpath("dicom-keywords.txt")
    keywords = resource.read_text(encoding="utf-8").split()
    # An alternation takes its first match, so a longer keyword comes first
    keywords.sort(key=len, reverse=True)
    camel_case = "|".join(map(_camel_case, keywords))
    # A keyword may touch a capital only where its own case marks the boundary
    word_start = "(?:(?<![A-Z])|(?=[A-Z][a-z]))"
    word_end = "(?![a-z])(?:(?<=[a-z])|(?![A-Z](?![a-z])))"
    return re.compile(
        f"(?:{word_start}(?:{'|'.join(keywords)})|(?<![A-Za-z0-9])(?:{camel_case}))"
        + f"s?{word_end}"
    )


def _camel_case(keyword: str) -> str:
    return _FIRST_WORD_PATTERN.sub(lambda match: match.group().lower(), keyword)


_FIRST_WORD_PATTERN = re.compile("^(?:[A-Z]+(?![a-z])|[A-Z])")
