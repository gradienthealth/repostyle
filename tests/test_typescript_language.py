from pathlib import Path

import pytest

from repostyle.languages import (
    TYPESCRIPT,
    block_spans,
    extract_comments,
    lex_typescript,
)
from repostyle.rules import (
    RS_ACRONYM_CASING,
    RS_COMMENT_TAG_FORMAT,
    RS_DOC_FILL,
    Violation,
    check_comment_tag_format,
    check_doc_fill,
    check_filename_casing,
)
from repostyle.runner import expand_paths, fix_path
from repostyle.suppressions import filter_suppressed

_PATH = Path("web/src/widget.tsx")

_MODULE = """\
import { a } from "./a";

/** A widget. */
export function Widget({ count }: Props) {
  const { x, y } = position;
  for (let i = 0; i < x; i++) {
    draw(i);
  }
  // style: ignore-block[RS001]
  if (y) {
    draw(y);
  } else {
    clear();
  }
  return <ul>{items.map((item) => { return <li>{item}</li>; })}</ul>;
}
"""


class TestTypeScriptComments:
    def test_LineComments_YieldOwnLineAndTrailing(self) -> None:
        assert _comments("// lead\nconst x = 1; // trail\n") == [
            (1, 0, False, "// lead"),
            (2, 13, True, "// trail"),
        ]

    @pytest.mark.parametrize(
        "source",
        [
            'const s = "a // b";',
            "const s = 'it\\'s // b';",
            "const s = `a // b\n// c`;",
            "const s = `${`// a ${b}`} // c`;",
            'const s = x.replace(/["\'`]\\/\\/[/"]/g, "");',
            "/* a // b */",
            "/**\n * a // b\n */",
            "const e = <a href='x'>see // {b} // c</a>;",
            "const e = <p>it's `fine` // here</p>;",
            'const e = <><img alt="it\'s // a" /> // text</>;',
        ],
        ids=[
            "string",
            "escaped_quote",
            "template",
            "nested_template",
            "regex",
            "block_comment",
            "jsdoc",
            "jsx_text",
            "jsx_text_quotes",
            "jsx_attribute",
        ],
    )
    def test_SlashesInsideLiteralOrText_NotAComment(self, source: str) -> None:
        assert _comments(source + "\n") == []

    @pytest.mark.parametrize(
        "source",
        [
            "const half = (a + b) / 2;",
            "const scale = (1 << bits) / 512;",
            "const pick = <T>(xs: T[]) => xs[0];",
            "const pick = <T,>(xs: T[]) => xs[0];",
            "const pick = async <T extends { a: 1 }>(x: T) => x;",
            "const m = new Map<string, Array<number>>();",
            "const e = <Foo render={() => <b>`</b>} />;",
            "const e = <Foo {...rest} on={(a) => a > 1} />;",
            "const s = `${{ a: `}` }.a}`;",
            "return <T,>x;",
        ],
        ids=[
            "division",
            "shift",
            "generic_arrow",
            "generic_arrow_in_tsx",
            "constrained_generic",
            "type_arguments",
            "element_in_attribute",
            "arrow_in_attribute",
            "object_in_template",
            "unclosed_element",
        ],
    )
    def test_AmbiguousSyntax_KeepsTheCommentAfterIt(self, source: str) -> None:
        column = len(source) + 1
        assert _comments(f"{source} // kept\n") == [(1, column, True, "// kept")]

    def test_CommentInsideATag_IsAComment(self) -> None:
        source = "const e = (\n  <Foo\n    // why\n    a={1}\n  />\n);\n"
        assert _comments(source) == [(3, 4, False, "// why")]

    def test_UnterminatedTemplate_KeepsCommentsBeforeIt(self) -> None:
        assert _comments("// kept\nconst s = `open\n// swallowed\n") == [
            (1, 0, False, "// kept")
        ]

    def test_JsxAndTemplateBraces_AreNotCodeBraces(self) -> None:
        tokens = lex_typescript("f(`${a}`, <b c={d}>{e}</b>);")
        assert [t.text for t in tokens if t.kind == "embed"] == ["${", "}"] + [
            "{",
            "}",
        ] * 2


class TestTypeScriptBlockSpans:
    def test_Statements_SpanThroughTheirOwnEnd(self) -> None:
        assert block_spans(_PATH, _MODULE) == (
            (1, 1),
            (3, 16),
            (5, 5),
            (6, 8),
            (7, 7),
            (10, 14),
            (11, 11),
            (13, 13),
            (15, 15),
            (15, 15),
        )

    def test_BlockDirective_CoversTheWholeIfStatement(self) -> None:
        findings = [
            Violation(line, 1, RS_ACRONYM_CASING, "acronym") for line in (7, 11, 13, 15)
        ]
        result = filter_suppressed(_PATH, findings, _MODULE)
        assert [violation.line for violation in result] == [7, 15]


class TestTypeScriptLayout:
    @pytest.mark.parametrize(
        "path",
        ["src/widget.test.tsx", "e2e/widget.spec.ts", "src/__tests__/widget.ts"],
        ids=["test_suffix", "spec_suffix", "tests_directory"],
    )
    def test_TestSuffixOrDirectory_IsTestFile(self, path: str) -> None:
        assert TYPESCRIPT.is_test_file(Path(path))

    def test_FileNamedForTests_IsNotTestFile(self) -> None:
        assert not TYPESCRIPT.is_test_file(Path("src/testing.ts"))

    def test_CamelCaseFile_IsExemptFromFilenameCasing(self) -> None:
        assert list(check_filename_casing(Path("src/useWidget.ts"))) == []

    @pytest.mark.parametrize(
        ("languages", "expected"),
        [("", []), ('languages = ["typescript"]', ["a.ts", "b.tsx"])],
        ids=["unlisted", "listed"],
    )
    def test_TypeScript_IsWalkedOnlyWhenListed(
        self, tmp_path: Path, languages: str, expected: list[str]
    ) -> None:
        _ = (tmp_path / "pyproject.toml").write_text(
            f"[tool.repostyle]\n{languages}\n", encoding="utf-8"
        )
        for name in ("a.ts", "b.tsx"):
            _ = (tmp_path / name).write_text("", encoding="utf-8")
        walked = [path.name for path in expand_paths([tmp_path])]
        assert [name for name in walked if name != "pyproject.toml"] == expected


class TestTypeScriptCommentRules:
    def test_ToDoWithoutATicket_IsFlagged(self) -> None:
        violations = check_comment_tag_format(_PATH, "// TODO: fix the label\n")
        assert [v.rule for v in violations] == [RS_COMMENT_TAG_FORMAT]

    @pytest.mark.parametrize(
        ("width", "rules"), [(80, []), (81, [RS_DOC_FILL])], ids=["fits", "overflows"]
    )
    def test_CommentLine_FillsToEightyColumns(
        self, width: int, rules: list[str]
    ) -> None:
        source = "// " + "word " * 14
        source += "w" * (width - len(source)) + "\n"
        assert [v.rule for v in check_doc_fill(_PATH, source)] == rules

    @pytest.mark.parametrize(
        "directive",
        [
            "@ts-expect-error the stub omits a field the test never reads.",
            "eslint-disable-next-line no-console -- the CLI prints its result.",
            "oxlint-disable-next-line no-console -- the CLI prints its result.",
            "prettier-ignore The matrix reads better in columns.",
        ],
        ids=["typescript", "eslint", "oxlint", "prettier"],
    )
    def test_ToolDirective_IsLeftAlone(self, tmp_path: Path, directive: str) -> None:
        source = f"// {directive} {'word ' * 12}end\nrun();\n"
        assert _fixed(tmp_path, source) == source

    @pytest.mark.parametrize(
        "code",
        [
            "const a = load();\n// const b = a.b;\n// return b;",
            "if (ready) {\n//   go();\n// }\n// stop();",
            "<Button>\n// Save\n// </Button>",
            "Shown.map((x) => {\n//   Draw,\n// });",
            '{ name: "a", value: 1 },\n// { name: "b", value: 2 },',
            "SetFilters: (filters: Filters) => void;",
        ],
        ids=["statements", "block", "jsx", "callback", "objects", "arrow_type"],
    )
    def test_CommentedOutCode_IsNotRewritten(self, tmp_path: Path, code: str) -> None:
        source = f"// {code}\nrun();\n"
        assert _fixed(tmp_path, source) == source

    def test_ProseWithParenthesesAndSemicolon_IsStillFilled(
        self, tmp_path: Path
    ) -> None:
        source = "// The badge (see below) reads this;\n// keep it cheap.\nrun();\n"
        assert _fixed(tmp_path, source) == (
            "// The badge (see below) reads this; keep it cheap.\nrun();\n"
        )


def _comments(source: str) -> list[tuple[int, int, bool, str]]:
    return [
        (comment.lineno, comment.column, comment.is_trailing, comment.string)
        for comment in extract_comments(_PATH, source)
    ]


def _fixed(directory: Path, source: str) -> str:
    """Returns `source` after every fixer has run over it as a `.tsx` file."""
    path = directory / "widget.tsx"
    _ = path.write_text(source, encoding="utf-8")
    _ = fix_path(path, frozenset({"RS009", "RS030", "RS054", "RS061"}))
    return path.read_text(encoding="utf-8")
