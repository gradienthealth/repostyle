from pathlib import Path

import pytest

from repostyle.cli import main


class TestIntegerSettings:
    @pytest.mark.parametrize(
        "key",
        [
            "max-source-file-lines",
            "max-test-file-lines",
            "package-module-limit",
            "parallel-construction-min-pairs",
        ],
    )
    @pytest.mark.parametrize(
        ("value", "shown"),
        [("0", "0"), ("-1", "-1"), ('"abc"', "'abc'"), ("true", "True")],
        ids=["zero", "negative", "string", "boolean"],
    )
    def test_InvalidValue_ReturnsTwoAndReportsConfigError(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        key: str,
        value: str,
        shown: str,
    ) -> None:
        _ = (tmp_path / "pyproject.toml").write_text(
            f"[tool.repostyle]\n{key} = {value}\n", encoding="utf-8"
        )
        target = tmp_path / "x.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        exit_code = main([str(target)])
        captured = capsys.readouterr()
        assert exit_code == 2
        assert captured.err == (
            f"repostyle: invalid `{key}` value {shown}: expected a positive integer\n"
        )
        assert captured.out == ""
