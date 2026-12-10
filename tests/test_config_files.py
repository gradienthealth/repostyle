from pathlib import Path

import pytest

from repostyle.cli import main
from repostyle.runner import (
    expand_paths,
    find_config_file,
    repo_root,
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
        assert repo_root([nested]) == tmp_path
        assert resolve_baseline_path([nested]) == tmp_path / "style-baseline.json"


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
