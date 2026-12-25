"""TypeScript naming rules: acronyms as words and spelled-out words."""

from collections.abc import Iterator
from pathlib import Path

from repostyle.languages import TSX, TypeScriptName, language_for, typescript_names
from repostyle.rules._violation import (
    RS_ACRONYM_CASING,
    RS_BANNED_ABBREVIATION,
    Violation,
)
from repostyle.rules.naming.naming_abbreviations import (
    BANNED_ABBREVIATIONS,
    acronym_runs,
    identifier_words,
)
from repostyle.rules.typescript._dicom_keywords import without_dicom_keywords


def check_typescript_acronym_as_word(path: Path, source: str) -> Iterator[Violation]:
    """A name writes an acronym as a word: `userId`, not `userID`.

    Fires on two or more capitals that stand as one word, known acronym or not,
    in a declared variable, function, type, or parameter. A name all in
    capitals (`API_URL`) and a lone capital (`getAValue`) are exempt, and so is
    a DICOM attribute keyword (`studyInstanceUID`, `selectedPatientID`) unless
    its capitals run into another word's (`patientIDURL`).
    """
    for name in _names(path, source):
        if name.text.isupper() or not any(acronym_runs(name.text)):
            continue
        for run, word in acronym_runs(without_dicom_keywords(name.text)):
            yield Violation(
                name.line,
                name.column + 1,
                RS_ACRONYM_CASING,
                f"'{name.text}' writes the acronym '{run}' in capitals; Google "
                + f"TypeScript style writes it as a word, '{word}'",
            )


def check_typescript_banned_abbreviation(
    path: Path, source: str
) -> Iterator[Violation]:
    """Flags a declared name that drops letters from a known word.

    Matches `BANNED_ABBREVIATIONS` against each camel-case or underscore word
    of a variable, function, type, or parameter.
    """
    for name in _names(path, source):
        for word in identifier_words(name.text):
            if word in BANNED_ABBREVIATIONS:
                yield Violation(
                    name.line,
                    name.column + 1,
                    RS_BANNED_ABBREVIATION,
                    f"'{name.text}' uses the abbreviation '{word}'; spell the "
                    + "word out",
                )


def _names(path: Path, source: str) -> Iterator[TypeScriptName]:
    return typescript_names(source, has_jsx=language_for(path) is TSX)
