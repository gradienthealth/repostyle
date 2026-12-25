r"""Rules for comment content and formatting.

RS022 standardizes special comments. A special comment carries one of a small
set of tags and points at a tracking ticket, so an agent reading the finding
learns the canonical form rather than guessing one. The canonical form is
`TAG(TICKET): message`, where the tag is one of a configured allowed set
(`TODO`, `FIXME`, `NOTE`, `HACK` by default) and the ticket matches a
configured pattern (the Linear-id shape `[A-Z]+-\\d+`, plus the literal
`NO-ISSUE`, by default).

A comment whose leading token looks like a tag but deviates is flagged: a tag
outside the allowed set (`XXX`, `BUG`), wrong casing (`# todo`), missing
parentheses (`TODO PROC-1`), a missing ticket (`TODO: fix`), a name instead of
a ticket (`TODO(sai)`), or a wrong separator after the parenthesized ticket.
Both the allowed tag set and the ticket pattern are read from the
`[tool.repostyle]` table, so a repo expresses its own ticket shape; with no
config the defaults apply.

RS038 keeps a wrapped tag comment readable as one unit: a continuation line of
a `TODO(TICKET): ...` comment is indented past the tag, so the wrapped text
reads as subordinate to it. A contiguous run of `#` comments at one column is
the unit, so an independent note is set off by a blank line rather than folded
into the tag.

RS030 holds a comment to the house terminal-punctuation rule: a prose comment
ends with terminal punctuation, while a single-line fragment does not. The
check spans Python, TOML, YAML, and shell comments alike, and its `--fix` half
repairs Python comments in place.

RS045 flags a temporal or edit-narrative marker in a comment, the same curated
set it holds docstrings to, so a comment states the code's present contract
rather than narrating the change that produced it. It spans Python, TOML, YAML,
and shell comments alike.

RS054 standardizes the sentence dash a comment sets a clause off with: an em
dash, a spaced en dash, or a mis-spaced hyphen form is flagged and, under
`--fix`, rewritten to the house ` -- `. It spans the same four languages; the
fix repairs Python in place.

RS055 bans the banner comment -- a standalone line drawn out of rule
characters, whether a bare divider or a framed section title like
`# --- main ---`. A file reaching for one wants higher-level modularization, so
the ban is outright rather than a canonical shape: split the module, gather the
section into a class, or open the run with a sentence comment. It spans the
same four languages.
"""

import re
from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path

from repostyle._comment_prose import (
    holds_brace_code,
    is_code_fragment,
    is_directive_comment,
    is_prose_comment,
    standalone_comment_blocks,
)
from repostyle._config_files import find_config_file
from repostyle._prose_text import (
    STANDARD_SENTENCE_DASH,
    has_sentence_boundary,
    nonstandard_dashes_in_prose,
    temporal_markers,
)
from repostyle._punctuation import strip_trailing_closers, terminal_punctuation_fault
from repostyle._source_edits import EMPTY_LINES, join_source_lines
from repostyle.languages import COMMENT_SUFFIXES, comment_text, extract_comments
from repostyle.rules._violation import (
    RS_ACRONYM_CASING_IN_PROSE,
    RS_BANNER_COMMENT,
    RS_DISFAVORED_GCP_TERM,
    RS_NONSTANDARD_DASH,
    RS_TEMPORAL_MARKER,
    RS_TERMINAL_PUNCTUATION,
    Violation,
)
from repostyle.rules.naming.naming import (
    disfavored_gcp_terms_in_prose,
    effective_prose_acronyms,
    miscased_acronyms_in_prose,
)
from repostyle.rules.prose.comment_tags import (
    check_comment_tag_format as check_comment_tag_format,
)
from repostyle.rules.prose.comment_tags import (
    check_tag_comment_continuation_indent as check_tag_comment_continuation_indent,
)


def check_comment_terminal_punctuation(path: Path, source: str) -> Iterator[Violation]:
    """A prose comment's terminal punctuation must match its shape.

    A single-line comment that is one fragment reads as a label and must not
    end with a period; a comment spanning lines or running more than one
    sentence reads as prose and must end with `.`, `!`, or `?`. A tool
    directive, a coding line, and a commented-out statement are not prose and
    are left alone. The check runs over Python, TOML, YAML, and shell comments
    alike, since a `#` comment reads the same in each.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return
    for lineno, column, fault in _comment_terminal_faults(path, source):
        yield Violation(
            lineno,
            column + 1,
            RS_TERMINAL_PUNCTUATION,
            _comment_terminal_message(fault),
        )


def fix_comment_terminal_punctuation(
    path: Path, source: str, skip_lines: frozenset[int] = EMPTY_LINES
) -> str:
    """Repairs each flagged comment's terminal punctuation, the RS030 fix.

    A prose comment missing terminal punctuation gains a trailing `.`; a
    fragment carrying one drops it, including a period sitting before trailing
    closers (`note.)`), so the repair matches what the rule flags. A comment
    whose line is in `skip_lines` is left untouched.

    Returns:
        The source with each flagged comment's terminal punctuation repaired,
        unchanged when nothing repairs.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return source
    source_lines = source.splitlines()
    changed = False
    for lineno, _, fault in _comment_terminal_faults(path, source):
        if lineno in skip_lines:
            continue
        stripped = source_lines[lineno - 1].rstrip()
        if fault == "missing":
            source_lines[lineno - 1] = f"{stripped}."
            changed = True
            continue
        core = strip_trailing_closers(stripped)
        if core.endswith("."):
            source_lines[lineno - 1] = core[:-1] + stripped[len(core) :]
            changed = True
    return join_source_lines(source, source_lines) if changed else source


def _comment_terminal_faults(path: Path, source: str) -> Iterator[tuple[int, int, str]]:
    """Yields `(line, column, fault)` for each mispunctuated prose comment.

    Trailing comments and standalone blocks are both covered, so the check and
    its fixer see the same flagged locations. Comments are read across Python,
    TOML, YAML, and shell. The fault is `"missing"` or `"extra"`, per the house
    rule.
    """
    for comment in extract_comments(path, source):
        if not comment.is_trailing:
            continue
        text = comment_text(comment.string)
        if not is_prose_comment(text) or holds_brace_code((comment.string,)):
            continue
        fault = terminal_punctuation_fault(text, is_prose=has_sentence_boundary(text))
        if fault is not None:
            yield comment.lineno, comment.column, fault
    for block in standalone_comment_blocks(path, source):
        text = " ".join(comment_text(string) for _, _, string in block)
        if not is_prose_comment(text) or holds_brace_code(c[2] for c in block):
            continue
        is_prose = len(block) > 1 or has_sentence_boundary(text)
        fault = terminal_punctuation_fault(text, is_prose=is_prose)
        if fault is None:
            continue
        last_line, last_column, _ = block[-1]
        yield last_line, last_column, fault


def _comment_terminal_message(fault: str) -> str:
    """Returns the violation message for a terminal-punctuation `fault`."""
    if fault == "missing":
        return "comment reads as prose; end it with terminal punctuation"
    return "comment reads as a fragment; drop the trailing period"


def check_comment_temporal_markers(path: Path, source: str) -> Iterator[Violation]:
    """Flags a temporal or edit-narrative marker in a comment.

    The curated set RS045 holds docstrings to -- phrases naming what the code
    once did, or how a change was reached -- is held over `#` comments too,
    which narrate the edit rather than the code just as a docstring can. A tool
    directive is skipped, and a marker quoted inside a backtick span is a
    referenced token, not narration, and is left alone. The check runs over
    Python, TOML, YAML, and shell comments alike, since a `#` comment reads the
    same in each.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return
    for comment in extract_comments(path, source):
        text = comment_text(comment.string)
        if is_directive_comment(text):
            continue
        for marker in temporal_markers(text):
            yield Violation(
                comment.lineno,
                comment.column + 1,
                RS_TEMPORAL_MARKER,
                f"comment narrates the edit history with '{marker}'; state the "
                + "code's current contract, not how it changed",
            )


def check_acronym_casing_in_comments(path: Path, source: str) -> Iterator[Violation]:
    """Flags a known acronym miscased in a comment.

    RS049's docstring rule carried to `#` comments: a whole word in a comment
    that case-insensitively matches a known acronym but is not in its canonical
    casing is flagged and, under `--fix`, recased (`ipv6` to `IPv6`, `Nat` to
    `NAT`). The resolved set, whole-word matching, and the backtick and URL
    exemptions are the docstring rule's; additionally a directive comment and a
    commented-out statement are skipped, since neither is prose to correct. The
    check runs over Python, TOML, YAML, and shell comments alike, since a `#`
    comment reads the same in each; the `--fix` half repairs Python comments in
    place.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return
    canonical_casing = effective_prose_acronyms(find_config_file(path))
    if not canonical_casing:
        return
    for comment in extract_comments(path, source):
        if not _is_correctable_comment(comment.string):
            continue
        for offset, found, canonical in miscased_acronyms_in_prose(
            comment.string, canonical_casing
        ):
            yield Violation(
                comment.lineno,
                comment.column + offset + 1,
                RS_ACRONYM_CASING_IN_PROSE,
                f"comment miscases the acronym '{canonical}' as '{found}'; "
                + f"write '{canonical}'",
            )


def fix_acronym_casing_in_comments(
    path: Path, source: str, skip_lines: frozenset[int] = EMPTY_LINES
) -> str:
    """Recases each miscased acronym in a comment, RS049's comment fix.

    Each occurrence the comment check flags is replaced in place with the
    acronym's canonical casing; the rewrite is case-only and never changes
    length. A comment whose line is in `skip_lines` is left untouched.

    Returns:
        The source with each flagged acronym recased, unchanged when nothing
        recases.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return source
    canonical_casing = effective_prose_acronyms(find_config_file(path))
    if not canonical_casing:
        return source
    source_lines = source.splitlines()
    changed = False
    for comment in extract_comments(path, source):
        if comment.lineno in skip_lines or not _is_correctable_comment(comment.string):
            continue
        line = source_lines[comment.lineno - 1]
        rewritten = _recased_comment_line(
            line, comment.column, comment.string, canonical_casing
        )
        if rewritten != line:
            source_lines[comment.lineno - 1] = rewritten
            changed = True
    return join_source_lines(source, source_lines) if changed else source


def check_disfavored_gcp_term_in_comments(
    path: Path, source: str
) -> Iterator[Violation]:
    """Flags a disfavored Google Cloud product or brand name in a comment.

    RS050's docstring rule carried to `#` comments: a whole-word occurrence of
    a term in the curated map (`GCP`, `GCS`, `Google Cloud Platform`, ...) is
    flagged and, under `--fix`, rewritten to its current form. The map, the
    whole-word case-insensitive matching, and the backtick and URL exemptions
    are the docstring rule's; additionally a directive comment and a
    commented-out statement are skipped. The check runs over Python, TOML,
    YAML, and shell comments alike, since a `#` comment reads the same in each;
    the `--fix` half repairs Python comments in place.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return
    for comment in extract_comments(path, source):
        if not _is_correctable_comment(comment.string):
            continue
        for offset, found, preferred in disfavored_gcp_terms_in_prose(comment.string):
            yield Violation(
                comment.lineno,
                comment.column + offset + 1,
                RS_DISFAVORED_GCP_TERM,
                f"comment uses the disfavored name '{found}'; write '{preferred}'",
            )


def fix_disfavored_gcp_term_in_comments(
    path: Path, source: str, skip_lines: frozenset[int] = EMPTY_LINES
) -> str:
    """Rewrites each disfavored Google Cloud name in a comment, RS050's fix.

    Each occurrence the comment check flags is replaced in place with its
    preferred form. A replacement changes length, so a comment's faults are
    applied right to left, keeping each earlier offset valid. A comment whose
    line is in `skip_lines` is left untouched.

    Returns:
        The source with each flagged name rewritten, unchanged when nothing
        rewrites.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return source
    source_lines = source.splitlines()
    changed = False
    for comment in extract_comments(path, source):
        if comment.lineno in skip_lines or not _is_correctable_comment(comment.string):
            continue
        line = source_lines[comment.lineno - 1]
        rewritten = _rewritten_comment_line(
            line, comment.column, disfavored_gcp_terms_in_prose(comment.string)
        )
        if rewritten != line:
            source_lines[comment.lineno - 1] = rewritten
            changed = True
    return join_source_lines(source, source_lines) if changed else source


def check_nonstandard_dash_in_comments(path: Path, source: str) -> Iterator[Violation]:
    """Flags a nonstandard sentence dash in a comment.

    RS054's docstring rule carried to `#` comments: an em dash (spaced or
    glued), a spaced en dash, a letter-flanked spaced hyphen, or a mis-spaced
    double hyphen doing sentence work is flagged and, under `--fix`, rewritten
    to the house ` -- `. The forms, guards, and backtick and URL exemptions are
    the docstring rule's; additionally a directive comment and a commented-out
    statement are skipped. The check runs over Python, TOML, YAML, and shell
    comments alike; the `--fix` half repairs Python comments in place.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return
    for comment in extract_comments(path, source):
        if not _is_correctable_comment(comment.string):
            continue
        for offset, found, _ in nonstandard_dashes_in_prose(comment.string):
            yield Violation(
                comment.lineno,
                comment.column + offset + 1,
                RS_NONSTANDARD_DASH,
                f"comment uses a nonstandard sentence dash {found!r}; "
                + f"write {STANDARD_SENTENCE_DASH!r}",
            )


def fix_nonstandard_dash_in_comments(
    path: Path, source: str, skip_lines: frozenset[int] = EMPTY_LINES
) -> str:
    """Rewrites each nonstandard sentence dash in a comment, RS054's fix.

    Each occurrence the comment check flags is replaced in place with the house
    ` -- `. A replacement changes length, so a comment's faults are applied
    right to left, keeping each earlier offset valid. A comment whose line is
    in `skip_lines` is left untouched.

    Returns:
        The source with each flagged dash rewritten, unchanged when nothing
        rewrites.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return source
    source_lines = source.splitlines()
    changed = False
    for comment in extract_comments(path, source):
        if comment.lineno in skip_lines or not _is_correctable_comment(comment.string):
            continue
        line = source_lines[comment.lineno - 1]
        rewritten = _rewritten_comment_line(
            line, comment.column, nonstandard_dashes_in_prose(comment.string)
        )
        if rewritten != line:
            source_lines[comment.lineno - 1] = rewritten
            changed = True
    return join_source_lines(source, source_lines) if changed else source


def _is_correctable_comment(comment_string: str) -> bool:
    """Reports whether a comment is prose to correct, not code or directive."""
    text = comment_text(comment_string)
    return not (is_directive_comment(text) or is_code_fragment(text))


def _recased_comment_line(
    line: str, column: int, comment_string: str, canonical_casing: Mapping[str, str]
) -> str:
    """Returns `line` with each miscased acronym in its comment recased.

    The comment begins at `column` on `line`, so a token offset within the
    comment shifts by `column` to index `line`. Each rewrite is case-only and
    length-preserving, so an earlier replacement leaves every later offset
    valid.
    """
    for offset, found, canonical in miscased_acronyms_in_prose(
        comment_string, canonical_casing
    ):
        start = column + offset
        if line[start : start + len(found)] == found:
            line = line[:start] + canonical + line[start + len(found) :]
    return line


def _rewritten_comment_line(
    line: str, column: int, faults: Iterable[tuple[int, str, str]]
) -> str:
    """Returns `line` with each `(offset, found, replacement)` fault applied.

    A fault's offset indexes the comment, which begins at `column` on `line`,
    so each offset shifts by `column`. A replacement changes length, so the
    faults are applied in descending offset order, keeping each earlier offset
    valid.
    """
    shifted = sorted(
        (
            (column + offset, found, replacement)
            for offset, found, replacement in faults
        ),
        reverse=True,
    )
    for start, found, replacement in shifted:
        if line[start : start + len(found)] == found:
            line = line[:start] + replacement + line[start + len(found) :]
    return line


_BANNER_CHARACTERS = frozenset("-=#*~_+")

_TABLE_BORDER_PATTERN = re.compile(r"\+[-=+]*\+")

_FRAMED_TITLE_PATTERN = re.compile(r"^[-=*~_+]{3,}\s|\s[-=*~_+]{3,}$")

_CODING_DECLARATION_PATTERN = re.compile(r"^-\*-\s.*coding[:=].*\s-\*-$")


def check_banner_comment(path: Path, source: str) -> Iterator[Violation]:
    """Flags a banner, section-divider, or framed-title comment.

    A standalone comment drawn out of rule characters -- a bare `# -----`
    divider, the frame lines boxing a `# TESTS` title, or a one-line framed
    title like `# --- main ---` -- decorates a grouping the code should express
    with structure. A divider is styled differently by every author and every
    file, so the set is banned outright rather than held to one canonical
    shape; each frame line of a boxed banner draws its own violation.

    A comment is a banner when its text is wholly rule characters, or when a
    run of three or more opens or closes it against whitespace. Bounding the
    run on the title side spares an ASCII scissors (`---8<---`) and an arrow
    (`----->`), whose runs abut their content. A run shorter than four
    characters standing alone is left alone too, sparing YAML's commented-out
    `# ---` document separator, as are the `+----+` ASCII-table border RS009
    already treats as verbatim content, PEP 263's `-*- coding: utf-8 -*-`
    declaration, and a trailing comment. The check runs over Python, TOML,
    YAML, and shell comments alike.
    """
    if path.suffix not in COMMENT_SUFFIXES:
        return
    for comment in extract_comments(path, source):
        if comment.is_trailing:
            continue
        text = comment.string[1:].strip()
        if not _is_banner_text(text):
            continue
        yield Violation(
            comment.lineno,
            comment.column + 1,
            RS_BANNER_COMMENT,
            "banner comment; delete the divider and express the grouping with "
            + "structure -- split the file, gather the section into a class "
            + "(test functions into a test class), or open the run with a "
            + "sentence comment",
        )


def _is_banner_text(text: str) -> bool:
    """Reports whether a comment's text is a divider or a framed title.

    `text` is the comment with its leading hash stripped and stripped of
    surrounding whitespace.
    """
    if _CODING_DECLARATION_PATTERN.match(text):
        return False
    if not set(text) - _BANNER_CHARACTERS:
        return len(text) >= 4 and not _TABLE_BORDER_PATTERN.fullmatch(text)
    return bool(_FRAMED_TITLE_PATTERN.search(text))
