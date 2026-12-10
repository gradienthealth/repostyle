from pathlib import Path

import pytest

from repostyle.cli import main
from repostyle.runner import find_config_file

_HELPER_MODULE = (
    '__all__ = ["run"]\n\n\ndef helper():\n    return 1\n\n\n'
    + "def run():\n    return helper()\n"
)
_SETTINGS = 'select = ["RS029"]\nerror = ["RS029"]\n'
_ORDERS = pytest.mark.parametrize(
    "order", [("alpha", "beta"), ("beta", "alpha")], ids=["alpha-first", "beta-first"]
)


class TestUnparsableConfig:
    def test_OwnConfig_FailsAtStartup(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        config = tmp_path / "pyproject.toml"
        _ = config.write_text("[tool.repostyle\n", encoding="utf-8")
        target = tmp_path / "app.py"
        _ = target.write_text(_HELPER_MODULE, encoding="utf-8")
        exit_code = main([str(target)])
        captured = capsys.readouterr()
        assert exit_code == 2
        assert captured.out == ""
        assert captured.err.startswith(f"repostyle: cannot parse {config}: ")

    def test_AncestorConsultedForOwnership_FailsAtStartup(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A member config without settings defers to a broken ancestor."""
        if find_config_file(tmp_path) is not None:
            pytest.skip("temp tree has an ancestor config file")
        config = tmp_path / "repostyle.toml"
        _ = config.write_text('select = ["RS029"\n', encoding="utf-8")
        _write(tmp_path / "pkg" / "pyproject.toml", "[project]\n")
        target = tmp_path / "pkg" / "app.py"
        _write(target, _HELPER_MODULE)
        exit_code = main([str(target)])
        captured = capsys.readouterr()
        assert exit_code == 2
        assert captured.err.startswith(f"repostyle: cannot parse {config}: ")


class TestEachProjectsBaseline:
    def test_MemberFileFirst_UsesTheRootBaseline(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A member with no settings of its own is checked at the root."""
        if find_config_file(tmp_path) is not None:
            pytest.skip("temp tree has an ancestor config file")
        _write(tmp_path / "pyproject.toml", f"[tool.repostyle]\n{_SETTINGS}")
        _write(tmp_path / "pkg" / "pyproject.toml", "[project]\n")
        member = tmp_path / "pkg" / "app.py"
        _write(member, _HELPER_MODULE)
        loose = tmp_path / "tool.py"
        _write(loose, "VALUE = 1\n")
        assert main(["--write-baseline", str(tmp_path)]) == 0
        _ = capsys.readouterr()
        assert main(["--no-explain-hint", str(member), str(loose)]) == 0
        assert capsys.readouterr().out == ""

    def test_FileWithoutSettings_UsesTheSameBaselineInAnyBatch(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        if find_config_file(tmp_path) is not None:
            pytest.skip("temp tree has an ancestor config file")
        _write(tmp_path / "pyproject.toml", "[project]\n")
        _write(tmp_path / "pkg" / "pyproject.toml", "[project]\n")
        member = tmp_path / "pkg" / "mod.py"
        _write(member, 'def f():\n    """Summary.\n\n    aaa\n    bbb\n    """\n')
        top = tmp_path / "top.py"
        _write(top, "VALUE = 1\n")
        assert main(["--write-baseline", str(tmp_path)]) == 0
        _ = capsys.readouterr()
        _ = main(["--no-explain-hint", str(top), str(member)])
        assert f"{member}:" not in capsys.readouterr().out

    @_ORDERS
    def test_SiblingProjects_EachUseTheirOwnBaseline(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        order: tuple[str, str],
    ) -> None:
        for name in ("alpha", "beta"):
            _write(tmp_path / name / "pyproject.toml", f"[tool.repostyle]\n{_SETTINGS}")
            _write(tmp_path / name / "app.py", _HELPER_MODULE)
        assert main(["--write-baseline", str(tmp_path / "alpha")]) == 0
        _ = capsys.readouterr()
        exit_code = main(["--no-explain-hint", *(str(tmp_path / n) for n in order)])
        out = capsys.readouterr().out
        assert exit_code == 1
        assert f"{tmp_path / 'alpha' / 'app.py'}:" not in out
        assert f"{tmp_path / 'beta' / 'app.py'}:4:1: error: RS029" in out

    def test_OptOutInAnyProject_RefusesTheWholeWrite(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _write(tmp_path / "alpha" / "pyproject.toml", f"[tool.repostyle]\n{_SETTINGS}")
        _write(
            tmp_path / "beta" / "pyproject.toml",
            f"[tool.repostyle]\nbaseline = false\n{_SETTINGS}",
        )
        for name in ("alpha", "beta"):
            _write(tmp_path / name / "app.py", _HELPER_MODULE)
        roots = [str(tmp_path / "alpha"), str(tmp_path / "beta")]
        assert main(["--write-baseline", *roots]) == 2
        assert "opts a project this run covers out" in capsys.readouterr().err
        assert not (tmp_path / "alpha" / ".repostyle-baseline.json").exists()


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_text(text, encoding="utf-8")
