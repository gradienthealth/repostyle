"""The languages repostyle reads, and the syntax each one exposes to rules.

Knowledge of one language's syntax -- how its comments are written, which spans
a block directive covers, where its tests live -- sits in this package behind a
`Language` record, so a new language arrives as one module and one registered
record rather than as edits across the rules.
"""

from repostyle._ast_helpers import walk_tree
from repostyle.languages._java import (
    JAVA_COMMENT_KINDS,
    JavaImport,
    JavaToken,
    java_imports,
    lex_java,
)
from repostyle.languages._java_declarations import (
    JAVA_TYPE_KINDS,
    JavaDeclaration,
    JavaParameter,
    java_code_tokens,
    java_declarations,
)
from repostyle.languages._model import (
    MARKER_PATTERN,
    CommentToken,
    Language,
    comment_at,
    comment_marker,
    comment_text,
)
from repostyle.languages._python import (
    ParseFailure,
    parse_python,
    python_parse_failure,
)
from repostyle.languages._registry import (
    COMMENT_SUFFIXES,
    DEFAULT_LANGUAGES,
    JAVA,
    LANGUAGES,
    LINTABLE_SUFFIXES,
    MARKDOWN,
    PYTHON,
    SHELL,
    TOML,
    TSX,
    TYPESCRIPT,
    YAML,
    block_spans,
    extract_comments,
    extract_folded_runs,
    language_for,
    unfixable_lines,
)
from repostyle.languages._typescript_lexer import (
    TYPESCRIPT_COMMENT_KINDS,
    TypeScriptToken,
    lex_typescript,
)
from repostyle.languages._typescript_names import TypeScriptName, typescript_names

__all__ = [
    "COMMENT_SUFFIXES",
    "DEFAULT_LANGUAGES",
    "JAVA",
    "JAVA_COMMENT_KINDS",
    "JAVA_TYPE_KINDS",
    "LANGUAGES",
    "LINTABLE_SUFFIXES",
    "MARKDOWN",
    "MARKER_PATTERN",
    "PYTHON",
    "SHELL",
    "TOML",
    "TSX",
    "TYPESCRIPT",
    "TYPESCRIPT_COMMENT_KINDS",
    "YAML",
    "CommentToken",
    "JavaDeclaration",
    "JavaImport",
    "JavaParameter",
    "JavaToken",
    "Language",
    "ParseFailure",
    "TypeScriptName",
    "TypeScriptToken",
    "block_spans",
    "comment_at",
    "comment_marker",
    "comment_text",
    "extract_comments",
    "extract_folded_runs",
    "java_code_tokens",
    "java_declarations",
    "java_imports",
    "language_for",
    "lex_java",
    "lex_typescript",
    "parse_python",
    "python_parse_failure",
    "typescript_names",
    "unfixable_lines",
    "walk_tree",
]
