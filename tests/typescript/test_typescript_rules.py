from pathlib import Path

import pytest

from repostyle.languages import typescript_names
from repostyle.rules import (
    check_jsdoc_tag_casing,
    check_jsdoc_tag_punctuation,
    check_typescript_acronym_as_word,
    check_typescript_banned_abbreviation,
    check_typescript_export_comment,
    check_typescript_sleepy_test,
)

_PATH = Path("web/src/widget.ts")
_TEST_PATH = Path("web/src/widget.test.ts")


class TestTypeScriptNames:
    @pytest.mark.parametrize(
        ("source", "names"),
        [
            ("const a = 1; let b; const E = {} as const;", ["a", "b", "E"]),
            ("const { a, b: c, d = { e: f }, ...g } = h;", ["c", "g"]),
            ("const [a, { b: c }, ...d] = e;", ["a", "c", "d"]),
            ("function f<T>(a: Map<string, X>, ...b: Y[]): Z {}", ["f", "a", "b"]),
            ("function* f(a = 1) {} const b = function* (c) {};", ["f", "a", "b", "c"]),
            ("yield* function* a(b = 1) {};", ["a", "b"]),
            ("rows.map(a => a.id).sort((b, c) => b - c);", ["a", "b", "c"]),
            ("const f = (a?: A): B => a;", ["f", "a"]),
            ("class A { constructor(private readonly b: B) {} }", ["A", "b"]),
            ("class A { get(@Param('id') id: string): B {} }", ["A", "id"]),
            ("type A = B; interface C<D> {} enum E {}", ["A", "C", "E"]),
            ("const { [k.a]: b } = c;", ["b"]),
            ("function f(a = b > 0, c = d(e, g)) {}", ["f", "a", "c"]),
            ("const [a = b<C, D>()] = e;", ["a"]),
            ("class A { get(@h.Param() id: B) {} }", ["A", "id"]),
            ("a.function(b); import type C = require('d');", []),
            ("if (a) { b(c); } while (d) { e.type = f; }", []),
        ],
        ids=[
            "variables",
            "object_pattern",
            "array_pattern",
            "function",
            "generators",
            "delegated_generator",
            "arrows",
            "arrow_with_return_type",
            "parameter_property",
            "decorated_parameter",
            "types",
            "computed_key",
            "comparison_default",
            "generic_default",
            "qualified_decorator",
            "keyword_properties",
            "uses",
        ],
    )
    def test_Declarations_YieldTheirNames(self, source: str, names: list[str]) -> None:
        found = [name.text for name in typescript_names(source, has_jsx=False)]
        assert found == names

    def test_DeeplyNestedPattern_IsRead(self) -> None:
        source = f"const {'[' * 2000}a{']' * 2000} = b;"
        found = [name.text for name in typescript_names(source, has_jsx=False)]
        assert found == ["a"]


class TestTypeScriptNaming:
    @pytest.mark.parametrize(
        ("name", "word"),
        [
            ("userID", "Id"),
            ("parseSSELines", "Sse"),
            ("rowIDs", "Ids"),
            ("DICOMViewer", "Dicom"),
            ("displaySetUID", "Uid"),
            ("studyInstanceUIDFromURL", "Url"),
            ("patientIDE", "Ide"),
            ("studyInstanceUIDsCSV", "Csv"),
            ("SOPInstanceStatusURL", "Url"),
            ("MRStudyInstanceUID", "Mr"),
        ],
    )
    def test_CapitalizedAcronym_IsFlagged(self, name: str, word: str) -> None:
        found = list(check_typescript_acronym_as_word(_PATH, f"const {name} = 1;\n"))
        assert [violation.col for violation in found] == [7]
        assert found[0].message.endswith(f"as a word, '{word}'")

    @pytest.mark.parametrize(
        "name", ["userId", "API_URL", "URL", "getAValue", "getXAsRow"]
    )
    def test_AcceptedCasing_IsNotFlagged(self, name: str) -> None:
        source = f"const {name} = 1;\n"
        assert list(check_typescript_acronym_as_word(_PATH, source)) == []

    @pytest.mark.parametrize(
        "name",
        [
            "studyInstanceUID",
            "StudyInstanceUID",
            "sopInstanceUID",
            "patientID",
            "studyInstanceUIDs",
            "selectedStudyInstanceUID",
            "seriesInstanceUIDToRow",
            "_studyInstanceUID",
            "study_PatientID",
            "getAStudyInstanceUID",
        ],
    )
    def test_DicomKeyword_KeepsItsSpelling(self, name: str) -> None:
        source = f"const {name} = 1;\n"
        assert list(check_typescript_acronym_as_word(_PATH, source)) == []

    def test_Abbreviation_IsFlaggedWhereDeclared(self) -> None:
        source = "const nextIdx = req.idx;\nsend({ idx: nextIdx });\n"
        found = list(check_typescript_banned_abbreviation(_PATH, source))
        assert [(v.line, v.col) for v in found] == [(1, 7)]


class TestJsdocTags:
    @pytest.mark.parametrize(
        ("tag", "casing_lines", "punctuation_lines"),
        [
            ("@param rows - The rows to count.", (), ()),
            ("@returns `true` when open.", (), ()),
            ("@returns true when open.", (), ()),
            ("@param rows - the rows to count.", (2,), ()),
            ("@param rows - The rows\n * to count", (), (3,)),
            ("@returns", (), ()),
            ("@param [rows=[]]", (), ()),
        ],
        ids=[
            "sentence",
            "code",
            "literal",
            "lowercase",
            "no_period",
            "bare",
            "bare_default",
        ],
    )
    def test_TagDescription_IsASentence(
        self,
        tag: str,
        casing_lines: tuple[int, ...],
        punctuation_lines: tuple[int, ...],
    ) -> None:
        source = f"/**\n * {tag}\n */\n"
        casing = tuple(v.line for v in check_jsdoc_tag_casing(_PATH, source))
        punctuation = tuple(v.line for v in check_jsdoc_tag_punctuation(_PATH, source))
        assert casing == casing_lines
        assert punctuation == punctuation_lines


class TestExportComment:
    @pytest.mark.parametrize(
        "declaration",
        [
            "export function f() {}",
            "export default class A {}",
            "export type A = B;",
            "export const a = 1;",
        ],
    )
    def test_LineCommentAboveExport_IsFlagged(self, declaration: str) -> None:
        source = f"// Returns the rows\n// that are open.\n{declaration}\n"
        found = list(check_typescript_export_comment(_PATH, source))
        assert [(v.line, v.col) for v in found] == [(1, 1)]

    @pytest.mark.parametrize(
        "source",
        [
            "// Returns the rows held.\nfunction f() {}\n",
            "// Returns the rows held.\n\nexport function f() {}\n",
            "// Kept for older callers.\nexport { a } from './a';\n",
            "// Kept for older callers.\nexport type { A } from './a';\n",
            "// Reads the rows.\n// Copyright 2026 Example Inc.\nexport const a = 1;\n",
            "// eslint-disable-next-line no-console\nexport const a = 1;\n",
            "/** Returns the rows held. */\nexport function f() {}\n",
        ],
        ids=[
            "private",
            "detached",
            "re_export",
            "type_export",
            "copyright",
            "directive",
            "jsdoc",
        ],
    )
    def test_OtherComment_IsAccepted(self, source: str) -> None:
        assert list(check_typescript_export_comment(_PATH, source)) == []


class TestTypeScriptSleepyTest:
    @pytest.mark.parametrize(
        "statement",
        [
            "await page.waitForTimeout(500);",
            "await new Promise((resolve) => setTimeout(resolve, 100));",
            "await new Promise((r: 'a b c') => setTimeout(r, 100));",
            "await new Promise<void>((r) => { setTimeout(r, 100); });",
        ],
        ids=["playwright", "promise", "string_type", "typed_promise"],
    )
    def test_FixedWait_IsFlagged(self, statement: str) -> None:
        found = list(check_typescript_sleepy_test(_TEST_PATH, statement))
        assert [violation.line for violation in found] == [1]

    @pytest.mark.parametrize(
        "statement",
        [
            "await new Promise((resolve) => setTimeout(resolve, 0));",
            "load = () => new Promise((r) => setTimeout(() => r(rows), 50));",
            "await page.waitForTimeout(0);",
            "await new Promise(start);\nsetTimeout(stop, 100);",
            "await new Promise((r) => { setTimeout(stop, 100); r(); });",
            "await expect(dialog).toBeVisible();",
        ],
        ids=[
            "zero_delay",
            "delayed_fake",
            "zero_playwright",
            "separate_timer",
            "other_callback",
            "condition",
        ],
    )
    def test_OtherWait_IsAccepted(self, statement: str) -> None:
        assert list(check_typescript_sleepy_test(_TEST_PATH, statement)) == []

    def test_FixedWaitOutsideATest_IsAccepted(self) -> None:
        source = "await page.waitForTimeout(500);\n"
        assert list(check_typescript_sleepy_test(_PATH, source)) == []
