from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from repostyle.cli import main
from repostyle.rules import (
    PACKAGE_RULES,
    RS_SHOULD_BE_PRIVATE,
    RS_SOURCE_MODULE_SIZE,
    Violation,
)
from repostyle.runner import (
    expand_paths,
    find_config_file,
    lint_package,
    lint_path,
    resolve_baseline_path,
    resolve_rules,
)


class TestRepostyleToml:
    def test_TopLevelSettings_ConfigureTheRun(self, tmp_path: Path) -> None:
        _ = (tmp_path / "repostyle.toml").write_text(
            'select = ["RS001"]\nlanguages = ["java"]\n', encoding="utf-8"
        )
        java = tmp_path / "Widget.java"
        _ = java.write_text("class Widget {}\n", encoding="utf-8")
        _ = (tmp_path / "tool.py").write_text("x = 1\n", encoding="utf-8")
        assert resolve_rules(find_config_file(tmp_path)).enabled == {"RS001"}
        assert expand_paths([tmp_path]) == [java]

    def test_BesidePyproject_TakesPrecedence(self, tmp_path: Path) -> None:
        _ = (tmp_path / "pyproject.toml").write_text(
            '[tool.repostyle]\nselect = ["RS002"]\n', encoding="utf-8"
        )
        _ = (tmp_path / "repostyle.toml").write_text(
            'select = ["RS001"]\n', encoding="utf-8"
        )
        assert resolve_rules(find_config_file(tmp_path)).enabled == {"RS001"}

    def test_ItsDirectory_AnchorsTheBaseline(self, tmp_path: Path) -> None:
        _ = (tmp_path / "repostyle.toml").write_text(
            'baseline = "style-baseline.json"\n', encoding="utf-8"
        )
        nested = tmp_path / "src"
        nested.mkdir()
        assert resolve_baseline_path(find_config_file(nested)) == (
            tmp_path / "style-baseline.json"
        )


class TestConfigLookupInALint:
    def test_BothConfigFiles_RuleReadsRepostyleToml(self, tmp_path: Path) -> None:
        _ = (tmp_path / "pyproject.toml").write_text(
            "[tool.repostyle]\nmax-source-file-lines = 5\n", encoding="utf-8"
        )
        _ = (tmp_path / "repostyle.toml").write_text(
            "max-source-file-lines = 1\n", encoding="utf-8"
        )
        target = tmp_path / "x.py"
        _ = target.write_text("a = 1\nb = 2\n", encoding="utf-8")
        violations = lint_path(target, {RS_SOURCE_MODULE_SIZE})
        assert [v.rule for v in violations] == [RS_SOURCE_MODULE_SIZE]

    def test_ConfigWrittenBetweenLints_IsReadByTheSecond(self, tmp_path: Path) -> None:
        target = tmp_path / "x.py"
        _ = target.write_text("a = 1\nb = 2\n", encoding="utf-8")
        before = lint_path(target, {RS_SOURCE_MODULE_SIZE})
        _ = (tmp_path / "repostyle.toml").write_text(
            "max-source-file-lines = 1\n", encoding="utf-8"
        )
        after = lint_path(target, {RS_SOURCE_MODULE_SIZE})
        assert before == []
        assert [v.rule for v in after] == [RS_SOURCE_MODULE_SIZE]

    def test_RelativeStartFromTwoDirectories_FindsEachConfig(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A package rule changes directory partway through one scan."""
        first, second = tmp_path / "first", tmp_path / "second"
        for project in (first, second):
            project.mkdir()
            _ = (project / "repostyle.toml").write_text("", encoding="utf-8")
        found: list[Path | None] = []

        def look_from_each(
            _files: Sequence[tuple[Path, str]],
        ) -> Iterator[tuple[Path, Violation]]:
            found.append(find_config_file(Path(".")))
            monkeypatch.chdir(second)
            found.append(find_config_file(Path(".")))
            yield from ()

        monkeypatch.setitem(PACKAGE_RULES, RS_SHOULD_BE_PRIVATE, (look_from_each,))
        monkeypatch.chdir(first)
        _ = lint_package([first / "repostyle.toml"], {RS_SHOULD_BE_PRIVATE})
        assert found == [first / "repostyle.toml", second / "repostyle.toml"]


class TestMalformedRuleSettingsCli:
    @pytest.mark.parametrize(
        ("config", "expected"),
        [
            ('[tool.repostyle.banned-imports]\n"*.py" = ["os", 42]\n', "*.py"),
            ('[tool.repostyle]\ncomment-tags = "TODO"\n', "comment-tags"),
            (
                "[tool.repostyle]\ncomment-ticket-pattern = 123\n",
                "comment-ticket-pattern",
            ),
            (
                '[tool.repostyle]\ncomment-ticket-pattern = "["\n',
                "comment-ticket-pattern",
            ),
        ],
        ids=[
            "banned_imports_non_string",
            "comment_tags_bare_string",
            "comment_ticket_pattern_non_string",
            "comment_ticket_pattern_invalid_regex",
        ],
    )
    def test_MalformedRuleSetting_ExitsTwoWithSingleDiagnostic(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        config: str,
        expected: str,
    ) -> None:
        _ = (tmp_path / "pyproject.toml").write_text(config, encoding="utf-8")
        target = tmp_path / "x.py"
        _ = target.write_text("# TODO(PROC-1): fix\nimport os\n", encoding="utf-8")
        exit_code = main([str(target)])
        captured = capsys.readouterr()
        lines = captured.err.splitlines()
        assert exit_code == 2
        assert captured.out == ""
        assert len(lines) == 1
        assert lines[0].startswith("repostyle: ")
        assert expected in lines[0]
