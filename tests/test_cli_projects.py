from pathlib import Path

import pytest

from repostyle.cli import main
from repostyle.runner import find_config_file

_HELPER_MODULE = (
    '__all__ = ["run"]\n\n\ndef helper():\n    return 1\n\n\n'
    + "def run():\n    return helper()\n"
)
_ACRONYM_SOURCE = "\n\nif True:\n    class FhirClient: ...\n"
_HELPER_CALLER = "from app import helper\n\nVALUE = helper()\n"
_ORDERS = pytest.mark.parametrize(
    "order", [("alpha", "beta"), ("beta", "alpha")], ids=["alpha-first", "beta-first"]
)


class TestSiblingProjects:
    @_ORDERS
    def test_MixedRun_MatchesSeparateRuns(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        order: tuple[str, str],
    ) -> None:
        _write_config(tmp_path / "alpha", 'select = ["RS029"]\n')
        _write_config(
            tmp_path / "beta", 'select = ["RS001", "RS029"]\nerror = ["RS029"]\n'
        )
        _ = (tmp_path / "alpha" / "app.py").write_text(
            _HELPER_MODULE + _ACRONYM_SOURCE, encoding="utf-8"
        )
        _ = (tmp_path / "beta" / "app.py").write_text(
            _HELPER_MODULE + _ACRONYM_SOURCE, encoding="utf-8"
        )
        separate = [_lint(capsys, tmp_path / name) for name in order]
        exit_code, out = _lint(capsys, *(tmp_path / name for name in order))
        assert out == "".join(run_out for _, run_out in separate)
        assert exit_code == 1
        assert sorted(code for code, _ in separate) == [0, 1]
        assert f"{tmp_path / 'alpha' / 'app.py'}:4:1: warning: RS029" in out
        assert f"{tmp_path / 'alpha' / 'app.py'}:13:5" not in out
        assert f"{tmp_path / 'beta' / 'app.py'}:4:1: error: RS029" in out
        assert f"{tmp_path / 'beta' / 'app.py'}:13:5: error: RS001" in out

    @_ORDERS
    def test_InvalidSettingInEitherProject_FailsAtStartup(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        order: tuple[str, str],
    ) -> None:
        _write_config(tmp_path / "alpha", 'select = ["RS029"]\n')
        _write_config(tmp_path / "beta", "package-module-limit = 0\n")
        for name in order:
            _ = (tmp_path / name / "app.py").write_text(
                _HELPER_MODULE, encoding="utf-8"
            )
        exit_code = main([str(tmp_path / name) for name in order])
        captured = capsys.readouterr()
        assert exit_code == 2
        assert captured.err == (
            "repostyle: invalid `package-module-limit` value 0: expected a "
            + "positive integer\n"
        )
        assert captured.out == ""


class TestNestedProject:
    def test_DirectoryArgument_LintsNestedProjectWithItsOwnSettings(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The inner project's settings and package scan stay its own.

        Each `app.py` uses its `helper` only within itself, so RS029 flags
        both: the inner module's call does not count for the outer project.
        """
        outer = tmp_path / "outer"
        inner = outer / "inner"
        _write_config(outer, 'select = ["RS029"]\n')
        _write_config(inner, 'select = ["RS029"]\nerror = ["RS029"]\n')
        _ = (outer / "app.py").write_text(_HELPER_MODULE, encoding="utf-8")
        _ = (inner / "app.py").write_text(_HELPER_MODULE, encoding="utf-8")
        separate = [_lint(capsys, outer / "app.py"), _lint(capsys, inner / "app.py")]
        exit_code, out = _lint(capsys, outer)
        assert exit_code == 1
        assert [line.split(" RS029")[0] for line in out.splitlines()] == [
            f"{outer / 'app.py'}:4:1: warning:",
            f"{inner / 'app.py'}:4:1: error:",
        ]
        assert out == "".join(run_out for _, run_out in separate)

    def test_MemberWithoutSettings_StaysInOuterProject(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A member config without repostyle settings sets no boundary."""
        outer = tmp_path / "outer"
        member = outer / "member"
        _write_config(outer, 'select = ["RS029"]\nerror = ["RS029"]\n')
        member.mkdir()
        _ = (member / "pyproject.toml").write_text(
            '[project]\nname = "member"\n', encoding="utf-8"
        )
        _ = (member / "app.py").write_text(_HELPER_MODULE, encoding="utf-8")
        exit_code, out = _lint(capsys, member / "app.py")
        assert exit_code == 1
        assert [line.split(" 'helper'")[0] for line in out.splitlines()] == [
            f"{member / 'app.py'}:4:1: error: RS029"
        ]


class TestTargetWithoutConfig:
    @pytest.mark.parametrize(
        "order",
        [("loose_a", "loose_b"), ("loose_b", "loose_a")],
        ids=["a-first", "b-first"],
    )
    def test_EachArgument_ScansItsOwnTree(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        order: tuple[str, str],
    ) -> None:
        """Files with no config above them scan from the argument naming them.

        The `helper` of `loose_a` lives in a subdirectory and is called from
        the argument's top level, so a scan from `loose_a` keeps it public.
        """
        if find_config_file(tmp_path) is not None:
            pytest.skip("temp tree has an ancestor config file")
        (tmp_path / "loose_a" / "sub").mkdir(parents=True)
        (tmp_path / "loose_b").mkdir()
        _ = (tmp_path / "loose_a" / "sub" / "app.py").write_text(
            _HELPER_MODULE, encoding="utf-8"
        )
        _ = (tmp_path / "loose_a" / "caller.py").write_text(
            _HELPER_CALLER, encoding="utf-8"
        )
        _ = (tmp_path / "loose_b" / "app.py").write_text(
            _HELPER_MODULE, encoding="utf-8"
        )
        separate = [_lint(capsys, tmp_path / name) for name in order]
        exit_code, out = _lint(capsys, *(tmp_path / name for name in order))
        assert out == "".join(run_out for _, run_out in separate)
        assert exit_code == max(code for code, _ in separate)
        assert f"{tmp_path / 'loose_b' / 'app.py'}:4:1: warning: RS029" in out
        assert "loose_a/sub/app.py:4:1: warning: RS029" not in out


def _lint(capsys: pytest.CaptureFixture[str], *paths: Path) -> tuple[int, str]:
    """Runs one lint over `paths` and returns its exit code and stdout."""
    exit_code = main(["--no-explain-hint", *(str(path) for path in paths)])
    return exit_code, capsys.readouterr().out


def _write_config(directory: Path, settings: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    _ = (directory / "pyproject.toml").write_text(
        f"[tool.repostyle]\n{settings}", encoding="utf-8"
    )
