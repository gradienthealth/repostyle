import json
from pathlib import Path

import pytest

from repostyle.cli import main

_ONE_FINDING = (
    '__all__ = ["run"]\n\n\ndef helper():\n    return 1\n\n\n'
    + "def run():\n    return helper()\n"
)
_TWO_FINDINGS = (
    '__all__ = ["run"]\n\n\ndef helper():\n    return 1\n\n\n'
    + "def other():\n    return 2\n\n\n"
    + "def run():\n    return helper() + other()\n"
)
type _Counts = dict[str, dict[str, int]]

_SETTINGS = '[tool.repostyle]\nselect = ["RS029"]\nerror = ["RS029"]\n'


class TestSplittingAProject:
    def test_UpdateBaseline_MovesCountsWithoutRaisingThem(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _write(tmp_path / "pyproject.toml", _SETTINGS)
        member = tmp_path / "pkg" / "app.py"
        _write(member, _ONE_FINDING)
        assert main(["--write-baseline", str(tmp_path)]) == 0
        _write(tmp_path / "pkg" / "pyproject.toml", _SETTINGS)
        _write(member, _TWO_FINDINGS)
        assert main(["--update-baseline", str(tmp_path)]) == 0
        root_counts = _counts(tmp_path / ".repostyle-baseline.json")
        member_counts = _counts(tmp_path / "pkg" / ".repostyle-baseline.json")
        assert "pkg/app.py" not in root_counts
        assert member_counts == {"app.py": {"RS029": 1}}
        _ = capsys.readouterr()
        assert main(["--no-explain-hint", str(member)]) == 1
        assert capsys.readouterr().out.count("error: RS029") == 1


class TestCheckedDestinations:
    def test_SharedDestination_WritesNothing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        for name in ("alpha", "beta"):
            _write(
                tmp_path / name / "pyproject.toml",
                f'{_SETTINGS}baseline = "../shared.json"\n',
            )
            _write(tmp_path / name / "app.py", _ONE_FINDING)
        roots = [str(tmp_path / "alpha"), str(tmp_path / "beta")]
        assert main(["--write-baseline", *roots]) == 2
        assert "both keep their baseline in" in capsys.readouterr().err
        assert not (tmp_path / "shared.json").exists()

    def test_UnwritableDestination_LeavesEarlierBaselinesUntouched(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        alpha = tmp_path / "alpha"
        _write(alpha / "pyproject.toml", _SETTINGS)
        _write(alpha / "app.py", "VALUE = 1\n")
        assert main(["--write-baseline", str(alpha)]) == 0
        before = (alpha / ".repostyle-baseline.json").read_bytes()
        _write(alpha / "app.py", _ONE_FINDING)
        beta = tmp_path / "beta"
        _write(beta / "pyproject.toml", f'{_SETTINGS}baseline = "missing/b.json"\n')
        _write(beta / "app.py", _ONE_FINDING)
        _ = capsys.readouterr()
        assert main(["--write-baseline", str(alpha), str(beta)]) == 2
        assert f"cannot write {beta / 'missing' / 'b.json'}" in capsys.readouterr().err
        assert (alpha / ".repostyle-baseline.json").read_bytes() == before

    def test_EmptyTargetThatOptsOut_RefusesTheWrite(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _write(tmp_path / "alpha" / "pyproject.toml", _SETTINGS)
        _write(tmp_path / "alpha" / "app.py", _ONE_FINDING)
        _write(
            tmp_path / "beta" / "pyproject.toml",
            f'{_SETTINGS}baseline = false\nexclude = ["*"]\n',
        )
        roots = [str(tmp_path / "alpha"), str(tmp_path / "beta")]
        assert main(["--write-baseline", *roots]) == 2
        assert "opts a project this run covers out" in capsys.readouterr().err

    def test_EveryWrittenBaseline_IsNamedOnStderr(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        for name in ("alpha", "beta"):
            _write(tmp_path / name / "pyproject.toml", _SETTINGS)
            _write(tmp_path / name / "app.py", _ONE_FINDING)
        roots = [str(tmp_path / "alpha"), str(tmp_path / "beta")]
        assert main(["--update-baseline", *roots]) == 0
        written = [
            line.split()[2]
            for line in capsys.readouterr().err.splitlines()
            if line.startswith("repostyle: wrote ")
        ]
        assert written == [
            str(tmp_path / name / ".repostyle-baseline.json")
            for name in ("alpha", "beta")
        ]


class TestBareCarriageReturn:
    def test_Config_FailsToParse(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        config = tmp_path / "pyproject.toml"
        _ = config.write_bytes(b'[tool.repostyle]\rselect = ["RS029"]\n')
        _write(tmp_path / "app.py", "VALUE = 1\n")
        assert main([str(tmp_path / "app.py")]) == 2
        assert capsys.readouterr().err.startswith(f"repostyle: cannot parse {config}")


def _counts(path: Path) -> _Counts:
    loaded: dict[str, _Counts] = json.loads(path.read_text(encoding="utf-8"))
    return loaded["counts"]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _ = path.write_text(text, encoding="utf-8")
