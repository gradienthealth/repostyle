import re
from pathlib import Path

import pytest

from repostyle.languages import (
    LINTABLE_SUFFIXES,
    TYPESCRIPT,
    block_spans,
    extract_comments,
    lex_typescript,
)
from repostyle.rules import (
    FIXABLE_RULES,
    RS_ACRONYM_CASING,
    RS_COMMENT_TAG_FORMAT,
    RS_DOC_FILL,
    Violation,
    check_comment_tag_format,
    check_doc_fill,
    check_filename_casing,
)
from repostyle.runner import expand_paths, fix_path, lint_path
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
            "if (x) /['\"`]/.test(y);",
            "if (x) { go(); }\n/['`]/.test(y);",
            "const half = i++ / 2 + '/'.length;",
            "const half = bounds.in / 2 + '/'.length;",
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
            "regex_after_condition",
            "regex_after_block",
            "division_after_increment",
            "division_after_keyword_property",
        ],
    )
    def test_AmbiguousSyntax_KeepsTheCommentAfterIt(self, source: str) -> None:
        kept = [comment[-1] for comment in _comments(f"{source} // kept\n")]
        assert kept == ["// kept"]

    def test_TypeAssertionOutsideTsx_IsNotAnElement(self) -> None:
        source = "const x = <T>foo;\n// kept\nconst s = '</T>';\n"
        comments = extract_comments(Path("web/src/widget.ts"), source)
        assert [comment.string for comment in comments] == ["// kept"]

    def test_CommentInsideATag_IsAComment(self) -> None:
        source = "const e = (\n  <Foo\n    // why\n    a={1}\n  />\n);\n"
        assert _comments(source) == [(3, 4, False, "// why")]

    def test_UnterminatedTemplate_KeepsCommentsBeforeIt(self) -> None:
        assert _comments("// kept\nconst s = `open\n// swallowed\n") == [
            (1, 0, False, "// kept")
        ]

    def test_JsxAndTemplateBraces_AreNotCodeBraces(self) -> None:
        tokens = lex_typescript("f(`${a}`, <b c={d}>{e}</b>);", has_jsx=True)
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

    @pytest.mark.parametrize(
        ("source", "span"),
        [
            ("function f() {}\nwhile (ok) {\n  run();\n}\n", (1, 1)),
            ("if (ok)\n  run();\nelse {\n  stop();\n}\n", (1, 5)),
            ("do {\n  run();\n} while (ok);\n", (1, 3)),
            ("function f() {}\n(() => {\n  run();\n})();\n", (1, 1)),
            ("/** F. */\nexport function f() {}\n(() => {\n  run();\n})();\n", (1, 2)),
            ("try {\n} finally {\n}\n(() => {\n  run();\n})();\n", (1, 3)),
            ("function f(): { a: A } {\n  run();\n}\n", (1, 3)),
        ],
        ids=[
            "while_after_function",
            "else_after_unbraced_if",
            "do_while",
            "call_after_function",
            "call_after_documented_export",
            "call_after_try",
            "object_return_type",
        ],
    )
    def test_FirstStatement_EndsWhereItsKeywordSays(
        self, source: str, span: tuple[int, int]
    ) -> None:
        assert max(s for s in block_spans(_PATH, source) if s[0] == 1) == span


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
            "const a = 1\n// const b = 2",
            "const x = 1; // first\n// const y = 2; // second",
            'const api = "GCP";',
            'const s = "foo.  bar";',
            "Remove(first)\n// remove(second)",
            'api?.send("GCP");',
            'api.send<string>("GCP");',
            'return "GCP"\n// throw new Error("GCP")',
        ],
        ids=[
            "statements",
            "block",
            "jsx",
            "callback",
            "objects",
            "arrow_type",
            "no_semicolons",
            "trailing_notes",
            "acronym_name",
            "double_space",
            "calls",
            "optional_call",
            "generic_call",
            "return_and_throw",
        ],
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


class TestTypeScriptFixSafety:
    @pytest.mark.parametrize(
        "source",
        [
            'if (ok) {} /[//]/.test("GCP");\n',
            'if (ok) /[//]/.test("GCP");\n',
            'const e = <Box<string> data="a\n// GCP\n" />;\n',
            'const e = <Box<A<string>> data="a\n// GCP\n">it\'s</Box>;\n',
            'const x = "a\u2028b";\n// This is short\n// and this is longer.\n',
            "const r = a! / 2; // style: ignore-file[RS050]\n// GCP\n",
            'const n = x + +/[//]/.test("GCP");\n',
            'const n = x++ + /[//]/.exec("a/GCP")!.length;\n',
            'const f = i < /[//]/.source.indexOf("GCP");\n',
            'const n = obj.if() / lookup("a/ // GCP");\n',
            'const e = <Box re={/[}]/} data="a\n// GCP\n" />;\n',
            'const e = <É data="a\n// GCP\n" />;\n',
            "const s = `a\n// GCP\n",
            'const e = <Code extends="ts">\n  // GCP\n</Code>;\n',
            '/// <reference path="./a.  b.d.ts" />\n',
            "// GCP\u2028",
        ],
        ids=[
            "regex_after_block",
            "regex_after_condition",
            "generic_element",
            "nested_generic_element",
            "unicode_line_separator",
            "directive_after_non_null_division",
            "regex_after_unary_plus",
            "regex_after_increment",
            "regex_after_comparison",
            "division_after_keyword_method",
            "regex_in_attribute",
            "unicode_element",
            "unclosed_template",
            "attribute_named_extends",
            "reference_directive",
            "final_line_separator",
        ],
    )
    def test_CodeThatLooksLikeAComment_IsNotRewritten(
        self, tmp_path: Path, source: str
    ) -> None:
        assert _fixed(tmp_path, source) == source

    def test_CommentAfterCode_IsReportedButNotRewritten(self, tmp_path: Path) -> None:
        source = "run(); // Uses GCP\n"
        assert _fixed(tmp_path, source) == source
        found = lint_path(tmp_path / "widget.tsx", frozenset({"RS050"}))
        assert [violation.line for violation in found] == [1]

    @pytest.mark.parametrize(
        "code",
        ["run((1);", 'const a = "abc\\"'],
        ids=["bracket", "string_ending_in_an_escaped_quote"],
    )
    def test_OwnLineCommentInAnUncleanFile_IsNotRewritten(
        self, tmp_path: Path, code: str
    ) -> None:
        source = f"// Uses GCP\n{code}\n"
        assert _fixed(tmp_path, source) == source

    @pytest.mark.parametrize(
        ("name", "source"),
        [
            ("a.py", 'x = "a\fHi.  Bye"\n# Hello.  Test\n'),
            ("A.java", 'class X { String x = "a\fHi.  Bye"; }\n// Hello.  Test\n'),
            ("B.java", '// String api = "GCP";\n// String foo = "bar";\n'),
        ],
        ids=["python_form_feed", "java_form_feed", "java_commented_out_code"],
    )
    def test_SharedFixers_LeaveOtherLanguagesCodeAlone(
        self, tmp_path: Path, name: str, source: str
    ) -> None:
        assert _fixed(tmp_path, source, name) == source


class TestPreCommitHook:
    def test_FileFilter_MatchesEveryLintedSuffix(self) -> None:
        hooks = Path(__file__).resolve().parent.parent / ".pre-commit-hooks.yaml"
        declared = re.search(r"files: '(.+)'", hooks.read_text(encoding="utf-8"))
        assert declared is not None
        pattern = re.compile(declared.group(1))
        assert [s for s in LINTABLE_SUFFIXES if not pattern.search(f"a{s}")] == []


def _comments(source: str) -> list[tuple[int, int, bool, str]]:
    return [
        (comment.lineno, comment.column, comment.is_trailing, comment.string)
        for comment in extract_comments(_PATH, source)
    ]


def _fixed(directory: Path, source: str, name: str = "widget.tsx") -> str:
    path = directory / name
    _ = path.write_text(source, encoding="utf-8")
    _ = fix_path(path, FIXABLE_RULES)
    return path.read_text(encoding="utf-8")
