import ast
import asyncio
import contextvars
import gc
import symtable
import sys
import types
import warnings
import weakref
from collections.abc import Iterator
from pathlib import Path

import pytest

from repostyle.rules import (
    ALL_RULE_IDS,
    RS_ACRONYM_CASING,
    RS_DISCOURAGED_CLASS_SUFFIX,
    RS_DOC_FILL,
    RS_NO_DOUBLE_BACKTICKS,
    Severity,
    severity_of,
)
from repostyle.runner import (
    PARSE_FAILURE,
    find_config_file,
    fix_path,
    lint_package,
    lint_path,
    load_config,
    resolve_enabled_rules,
    resolve_promoted_rules,
    resolve_rules,
)

_UNDERWRAPPED_DOCSTRING = 'def f():\n    """Summary.\n\n    aaa\n    bbb\n    """\n'

_ACRONYM_AND_SUFFIX_SOURCE = "class FhirManager: ...\n"


class TestResolveEnabledRules:
    @pytest.mark.parametrize("config", [None, {}], ids=["missing_table", "empty_table"])
    def test_MissingOrEmptyConfig_EnablesAllRules(
        self, config: dict[str, object] | None
    ) -> None:
        assert resolve_enabled_rules(config) == set(ALL_RULE_IDS)

    def test_SelectSubset_EnablesOnlyThose(self) -> None:
        config = {"select": [RS_ACRONYM_CASING, RS_DISCOURAGED_CLASS_SUFFIX]}
        assert resolve_enabled_rules(config) == {
            RS_ACRONYM_CASING,
            RS_DISCOURAGED_CLASS_SUFFIX,
        }

    def test_Ignore_RemovesRuleFromAll(self) -> None:
        enabled = resolve_enabled_rules({"ignore": [RS_ACRONYM_CASING]})
        assert RS_ACRONYM_CASING not in enabled
        assert enabled == set(ALL_RULE_IDS) - {RS_ACRONYM_CASING}

    def test_SelectThenIgnore_AppliesDifference(self) -> None:
        config = {
            "select": [RS_ACRONYM_CASING, RS_DISCOURAGED_CLASS_SUFFIX],
            "ignore": [RS_DISCOURAGED_CLASS_SUFFIX],
        }
        assert resolve_enabled_rules(config) == {RS_ACRONYM_CASING}

    def test_UnknownRuleIdInSelect_Raises(self) -> None:
        with pytest.raises(ValueError, match="RS999"):
            _ = resolve_enabled_rules({"select": [RS_ACRONYM_CASING, "RS999"]})

    def test_UnknownRuleIdInIgnore_Raises(self) -> None:
        with pytest.raises(ValueError, match="RS999"):
            _ = resolve_enabled_rules({"ignore": ["RS999"]})

    def test_AllUnknownSelect_RaisesRatherThanRunningNothing(self) -> None:
        with pytest.raises(ValueError, match="unknown repostyle rule id"):
            _ = resolve_enabled_rules({"select": ["RS999"]})

    @pytest.mark.parametrize(
        ("config", "key"),
        [
            ({"select": "RS079"}, "select"),
            ({"ignore": "RS080"}, "ignore"),
            ({"select": None}, "select"),
            ({"ignore": None}, "ignore"),
            ({"select": {"RS080"}}, "select"),
            ({"select": 123}, "select"),
            ({"ignore": [123]}, "ignore"),
        ],
        ids=[
            "scalar-select",
            "scalar-ignore",
            "none-select",
            "none-ignore",
            "set-select",
            "int-select",
            "non-string-ignore-item",
        ],
    )
    def test_NonArraySelectOrIgnore_Raises(
        self, config: dict[str, object], key: str
    ) -> None:
        with pytest.raises(ValueError, match=rf"`{key}`.*array"):
            _ = resolve_enabled_rules(config)


class TestResolvePromotedRules:
    @pytest.mark.parametrize(
        "config",
        [None, {}, {"error": []}],
        ids=["missing_table", "empty_table", "empty_error"],
    )
    def test_MissingOrEmptyError_PromotesNoIds(
        self, config: dict[str, object] | None
    ) -> None:
        assert resolve_promoted_rules(config) == set()

    def test_ErrorList_PromotesNamedIds(self) -> None:
        config = {"error": [RS_ACRONYM_CASING, RS_DISCOURAGED_CLASS_SUFFIX]}
        assert resolve_promoted_rules(config) == {
            RS_ACRONYM_CASING,
            RS_DISCOURAGED_CLASS_SUFFIX,
        }

    def test_UnknownRuleIdInError_Raises(self) -> None:
        with pytest.raises(ValueError, match="RS999"):
            _ = resolve_promoted_rules({"error": ["RS999"]})

    def test_DisabledRulePromoted_ValidatedIndependentlyOfSelect(self) -> None:
        config = {
            "warnings-as-errors": False,
            "select": [RS_DISCOURAGED_CLASS_SUFFIX],
            "error": [RS_ACRONYM_CASING],
        }
        assert resolve_promoted_rules(config) == {RS_ACRONYM_CASING}

    def test_WarningsAsErrors_PromotesEveryId(self) -> None:
        assert resolve_promoted_rules({"warnings-as-errors": True}) == set(ALL_RULE_IDS)

    def test_WarningsAsErrorsFalse_PromotesOnlyTheErrorList(self) -> None:
        config = {"warnings-as-errors": False, "error": [RS_ACRONYM_CASING]}
        assert resolve_promoted_rules(config) == {RS_ACRONYM_CASING}

    def test_UnknownIdBesideWarningsAsErrors_StillRaises(self) -> None:
        with pytest.raises(ValueError, match="RS999"):
            _ = resolve_promoted_rules({"warnings-as-errors": True, "error": ["RS999"]})

    @pytest.mark.parametrize(
        "value",
        ["RS080", None, {"RS080"}, True, [123]],
        ids=["scalar-string", "none", "set", "bool", "non-string-item"],
    )
    def test_NonArrayError_Raises(self, value: object) -> None:
        with pytest.raises(ValueError, match=r"`error`.*array"):
            _ = resolve_promoted_rules({"error": value})


class TestResolveRules:
    def test_OnePyproject_ResolvesEnabledAndPromoted(self, tmp_path: Path) -> None:
        pyproject = tmp_path / "pyproject.toml"
        _ = pyproject.write_text(
            "[tool.repostyle]\n"
            + "warnings-as-errors = false\n"
            + f'select = ["{RS_ACRONYM_CASING}", "{RS_DISCOURAGED_CLASS_SUFFIX}"]\n'
            + f'error = ["{RS_DISCOURAGED_CLASS_SUFFIX}"]\n',
            encoding="utf-8",
        )
        target = tmp_path / "x.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        resolution = resolve_rules(find_config_file(target))
        assert resolution.enabled == {RS_ACRONYM_CASING, RS_DISCOURAGED_CLASS_SUFFIX}
        assert resolution.promoted == {RS_DISCOURAGED_CLASS_SUFFIX}


class TestLintPathWithEnabledRules:
    def test_SelectSubset_RunsOnlyThoseRules(self, tmp_path: Path) -> None:
        target = tmp_path / "x.py"
        _ = target.write_text(_ACRONYM_AND_SUFFIX_SOURCE, encoding="utf-8")
        rules = {v.rule for v in lint_path(target, {RS_ACRONYM_CASING})}
        assert rules == {RS_ACRONYM_CASING}

    def test_DefaultAllRules_FlagsBothViolations(self, tmp_path: Path) -> None:
        target = tmp_path / "x.py"
        _ = target.write_text(_ACRONYM_AND_SUFFIX_SOURCE, encoding="utf-8")
        rules = {v.rule for v in lint_path(target, set(ALL_RULE_IDS))}
        assert RS_ACRONYM_CASING in rules
        assert RS_DISCOURAGED_CLASS_SUFFIX in rules

    def test_IgnoreRemovesRule_OnlyOtherFlagged(self, tmp_path: Path) -> None:
        target = tmp_path / "x.py"
        _ = target.write_text(_ACRONYM_AND_SUFFIX_SOURCE, encoding="utf-8")
        enabled = resolve_enabled_rules({"ignore": [RS_DISCOURAGED_CLASS_SUFFIX]})
        rules = {v.rule for v in lint_path(target, enabled)}
        assert RS_DISCOURAGED_CLASS_SUFFIX not in rules
        assert RS_ACRONYM_CASING in rules

    def test_SuppressionComment_DropsThatFinding(self, tmp_path: Path) -> None:
        target = tmp_path / "x.py"
        _ = target.write_text(
            "class FhirManager: ...  # style: ignore[RS001]\n", encoding="utf-8"
        )
        rules = {v.rule for v in lint_path(target, {RS_ACRONYM_CASING})}
        assert rules == set()

    def test_MarkdownDirectiveLookalike_DoesNotSuppress(self, tmp_path: Path) -> None:
        target = tmp_path / "doc.md"
        _ = target.write_text("# style: ignore and ``X`` here\n", encoding="utf-8")
        rules = {v.rule for v in lint_path(target, {RS_NO_DOUBLE_BACKTICKS})}
        assert rules == {RS_NO_DOUBLE_BACKTICKS}

    def test_RS005_CoversMarkdownAndDocstrings(self, tmp_path: Path) -> None:
        markdown = tmp_path / "doc.md"
        _ = markdown.write_text("See ``X`` here.\n", encoding="utf-8")
        python = tmp_path / "m.py"
        _ = python.write_text('"""See ``X`` here."""\n', encoding="utf-8")
        enabled = {RS_NO_DOUBLE_BACKTICKS}
        assert [v.rule for v in lint_path(markdown, enabled)] == [
            RS_NO_DOUBLE_BACKTICKS
        ]
        assert [v.rule for v in lint_path(python, enabled)] == [RS_NO_DOUBLE_BACKTICKS]


class TestLintPathParseFailure:
    def test_UnparsablePythonFile_ReportsOneErrorAtTheFault(
        self, tmp_path: Path
    ) -> None:
        target = tmp_path / "x.py"
        _ = target.write_text("x = 1\ndef broken(:\n", encoding="utf-8")
        violations = lint_path(target, set(ALL_RULE_IDS))
        assert [(v.line, v.rule) for v in violations] == [(2, PARSE_FAILURE)]
        assert violations[0].message.startswith("file does not parse")
        assert "broken" not in violations[0].message
        assert severity_of(PARSE_FAILURE) is Severity.ERROR

    def test_ScopeErrorThatAstAccepts_ReportsParseFailure(self, tmp_path: Path) -> None:
        target = tmp_path / "x.py"
        _ = target.write_text("def f(a, a): ...\n", encoding="utf-8")
        violations = lint_path(target, set(ALL_RULE_IDS))
        assert [(v.line, v.rule) for v in violations] == [(1, PARSE_FAILURE)]

    def test_ParserRecursionError_ReportsParseFailure(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        source = "too_deep_for_the_parser = 1\n"
        parse = ast.parse

        def _parse_too_deep(text: str) -> ast.Module:
            if text == source:
                raise RecursionError
            return parse(text)

        monkeypatch.setattr(ast, "parse", _parse_too_deep)
        target = tmp_path / "x.py"
        _ = target.write_text(source, encoding="utf-8")
        violations = lint_path(target, set())
        assert [(v.line, v.col, v.rule) for v in violations] == [(1, 1, PARSE_FAILURE)]

    def test_ByteOrderMark_ParsesLikePython(self, tmp_path: Path) -> None:
        target = tmp_path / "x.py"
        _ = target.write_text("\ufeffx = 1\n", encoding="utf-8")
        assert lint_path(target, set()) == []

    def test_NoRulesEnabled_StillReportsTheParseFailure(self, tmp_path: Path) -> None:
        target = tmp_path / "x.py"
        _ = target.write_text("def broken(:\n", encoding="utf-8")
        assert [v.rule for v in lint_path(target, set())] == [PARSE_FAILURE]

    def test_UnparsableNonPythonFile_NoParseFailure(self, tmp_path: Path) -> None:
        target = tmp_path / "doc.md"
        _ = target.write_text("def broken(:\n", encoding="utf-8")
        assert lint_path(target, set(ALL_RULE_IDS)) == []


class TestParseLifetime:
    def test_RepeatedLintPathCalls_ParseOncePerCall(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Every rule shares one call's parse, and no call keeps it afterward.

        A parse resolves the source's scopes, so counting the scope tables
        built for `<source>` counts parses.
        """
        target = tmp_path / "x.py"
        _ = target.write_text(f"# {target}\nvalue = 1\n", encoding="utf-8")
        parsed: list[str] = []
        build_table = symtable.symtable

        def counting_symtable(
            code: str, filename: str, compile_type: str
        ) -> symtable.SymbolTable:
            if filename == "<source>":
                parsed.append(code)
            return build_table(code, filename, compile_type)

        monkeypatch.setattr(symtable, "symtable", counting_symtable)
        _ = lint_path(target, set(ALL_RULE_IDS))
        _ = lint_path(target, set(ALL_RULE_IDS))
        assert len(parsed) == 2

    def test_AsyncioPartlyImported_LintsAsIfNoTaskRuns(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A thread importing asyncio can expose it before `current_task`."""
        target = tmp_path / "x.py"
        _ = target.write_text(f"# {target}\nVALUE = 1\n", encoding="utf-8")
        expected = lint_path(target, set(ALL_RULE_IDS))
        monkeypatch.setitem(sys.modules, "asyncio", types.ModuleType("asyncio"))
        assert lint_path(target, set(ALL_RULE_IDS)) == expected

    def test_ClosedScan_ReleasesTheTaskThatOpenedIt(self, tmp_path: Path) -> None:
        """A context copied in a task's scan does not keep the task alive."""
        copies: list[contextvars.Context] = []
        tasks: weakref.WeakSet[asyncio.Task[object]] = weakref.WeakSet()

        def copying_paths() -> Iterator[Path]:
            copies.append(contextvars.copy_context())
            yield tmp_path / "x.py"

        async def lint_in_task() -> object:
            task = asyncio.current_task()
            assert task is not None
            tasks.add(task)
            return lint_package(copying_paths(), set[str]())

        _ = asyncio.run(lint_in_task())
        _ = gc.collect()
        assert len(copies) == 1
        assert len(tasks) == 0

    def test_SyntaxWarningAsError_ReportsParseFailure(self, tmp_path: Path) -> None:
        """A caller's filters apply to the parse, as they would to Python's."""
        target = tmp_path / "x.py"
        _ = target.write_text(f"# {target}\nregex = '\\d'\n", encoding="utf-8")
        with warnings.catch_warnings():
            warnings.simplefilter("error", SyntaxWarning)
            violations = lint_path(target, set())
        assert [(v.line, v.rule) for v in violations] == [(2, PARSE_FAILURE)]

    def test_InvalidEscape_WarnsTheCallerAndKeepsItsFilters(
        self, tmp_path: Path
    ) -> None:
        target = tmp_path / "x.py"
        _ = target.write_text(f"# {target}\nregex = '\\d'\n", encoding="utf-8")
        before = list(warnings.filters)
        with pytest.warns(SyntaxWarning, match="invalid escape sequence"):
            _ = lint_path(target, set(ALL_RULE_IDS))
        assert warnings.filters == before


class TestLoadConfig:
    def test_ReadsRepostyleTable_FromPyproject(self, tmp_path: Path) -> None:
        pyproject = tmp_path / "pyproject.toml"
        _ = pyproject.write_text(
            '[tool.repostyle]\nselect = ["RS001"]\nignore = ["RS011"]\n',
            encoding="utf-8",
        )
        config = load_config(pyproject)
        assert config == {"select": ["RS001"], "ignore": ["RS011"]}

    def test_MissingTable_ReturnsNone(self, tmp_path: Path) -> None:
        pyproject = tmp_path / "pyproject.toml"
        _ = pyproject.write_text('[tool.other]\nfoo = "bar"\n', encoding="utf-8")
        assert load_config(pyproject) is None


class TestResolveRulesSelection:
    def test_NearestPyprojectResolvesSelection_WalkingUp(self, tmp_path: Path) -> None:
        pyproject = tmp_path / "pyproject.toml"
        _ = pyproject.write_text(
            '[tool.repostyle]\nselect = ["RS001"]\n', encoding="utf-8"
        )
        nested = tmp_path / "src" / "pkg"
        nested.mkdir(parents=True)
        target = nested / "x.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        assert resolve_rules(find_config_file(target)).enabled == {RS_ACRONYM_CASING}

    def test_NoPyprojectInTree_DefaultsToAllRules(self, tmp_path: Path) -> None:
        target = tmp_path / "lonely.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        if find_config_file(target) is not None:
            pytest.skip("temp tree has an ancestor pyproject.toml")
        assert resolve_rules(find_config_file(target)).enabled == set(ALL_RULE_IDS)


class TestFixPath:
    def test_UnderwrappedDocstring_RewritesFileAndReportsChange(
        self, tmp_path: Path
    ) -> None:
        target = tmp_path / "x.py"
        _ = target.write_text(_UNDERWRAPPED_DOCSTRING, encoding="utf-8")
        assert fix_path(target, {RS_DOC_FILL}) is True
        assert "    aaa bbb\n" in target.read_text(encoding="utf-8")

    @pytest.mark.parametrize(
        ("filename", "source", "enabled"),
        [
            (
                "x.py",
                'def f():\n    """Summary.\n\n    aaa bbb\n    """\n',
                {RS_DOC_FILL},
            ),
            ("x.py", _UNDERWRAPPED_DOCSTRING, {RS_ACRONYM_CASING}),
            ("doc.md", "aaa\nbbb\n", {RS_DOC_FILL}),
            ("x.py", "# style: ignore-file\n" + _UNDERWRAPPED_DOCSTRING, {RS_DOC_FILL}),
        ],
        ids=["already_filled", "rule_off", "non_python", "file_suppressed"],
    )
    def test_NoFixableFinding_LeavesFileAndReportsFalse(
        self, tmp_path: Path, filename: str, source: str, enabled: set[str]
    ) -> None:
        target = tmp_path / filename
        _ = target.write_text(source, encoding="utf-8")
        assert fix_path(target, enabled) is False
        assert target.read_text(encoding="utf-8") == source

    def test_LineSuppressed_LeavesUnitUntouched(self, tmp_path: Path) -> None:
        source = "# aaa\n# bbb  # style: ignore[RS009]\nx = 1\n"
        target = tmp_path / "x.py"
        _ = target.write_text(source, encoding="utf-8")
        assert fix_path(target, {RS_DOC_FILL}) is False
        assert target.read_text(encoding="utf-8") == source


class TestSeverityOf:
    @pytest.mark.parametrize(
        "rule_id", [RS_ACRONYM_CASING, "RS999"], ids=["known_rule", "unknown_id"]
    )
    def test_NoSeverityOverride_DefaultsToError(self, rule_id: str) -> None:
        assert severity_of(rule_id) is Severity.ERROR


@pytest.mark.parametrize("rule_id", sorted(ALL_RULE_IDS))
def test_EveryRuleIdRunnable_NoCrash(rule_id: str, tmp_path: Path) -> None:
    target = tmp_path / "probe.py"
    _ = target.write_text("x = 1\n", encoding="utf-8")
    assert isinstance(lint_path(target, {rule_id}), list)
