import json
import os
from pathlib import Path

import pytest

from repostyle.cli import main
from repostyle.runner import find_config_file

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


class TestMovedFiles:
    def test_UpdateAfterASplit_RefusesUntilRewritten(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _write(tmp_path / "pyproject.toml", _SETTINGS)
        member = tmp_path / "pkg" / "app.py"
        _write(member, _ONE_FINDING)
        assert main(["--write-baseline", str(tmp_path)]) == 0
        root_baseline = tmp_path / ".repostyle-baseline.json"
        before = root_baseline.read_bytes()
        _write(tmp_path / "pkg" / "pyproject.toml", _SETTINGS)
        _write(member, _TWO_FINDINGS)
        _ = capsys.readouterr()
        assert main(["--update-baseline", str(tmp_path)]) == 2
        err = capsys.readouterr().err
        assert f"{root_baseline} lists {member}" in err
        assert str(tmp_path / "pkg" / ".repostyle-baseline.json") in err
        assert root_baseline.read_bytes() == before
        assert not (tmp_path / "pkg" / ".repostyle-baseline.json").exists()
        assert main(["--write-baseline", str(tmp_path)]) == 0
        assert main(["--update-baseline", str(tmp_path)]) == 0
        assert "pkg/app.py" not in _counts(root_baseline)

    def test_UpdateAfterRemovingAProject_RefusesWhileItsBaselineLists(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _write(tmp_path / "pyproject.toml", _SETTINGS)
        member = tmp_path / "pkg" / "app.py"
        _write(member, _ONE_FINDING)
        _write(tmp_path / "pkg" / "pyproject.toml", _SETTINGS)
        assert main(["--write-baseline", str(tmp_path)]) == 0
        (tmp_path / "pkg" / "pyproject.toml").unlink()
        _ = capsys.readouterr()
        assert main(["--update-baseline", str(tmp_path)]) == 2
        old = tmp_path / "pkg" / ".repostyle-baseline.json"
        assert f"{old} lists {member}" in capsys.readouterr().err

    def test_ActiveBaselineInASubdirectory_IsNotAbandoned(self, tmp_path: Path) -> None:
        _write(
            tmp_path / "pyproject.toml",
            f'{_SETTINGS}baseline = "pkg/.repostyle-baseline.json"\n',
        )
        _write(tmp_path / "app.py", _ONE_FINDING)
        _write(tmp_path / "pkg" / "app.py", _ONE_FINDING.replace("helper", "assist"))
        assert main(["--write-baseline", str(tmp_path)]) == 0
        assert main(["--update-baseline", str(tmp_path)]) == 0
        assert _counts(tmp_path / "pkg" / ".repostyle-baseline.json") == {
            "app.py": {"RS029": 1},
            "pkg/app.py": {"RS029": 1},
        }

    def test_ConfiglessParentOfAProject_Updates(self, tmp_path: Path) -> None:
        if find_config_file(tmp_path) is not None:
            pytest.skip("temp tree has an ancestor config file")
        _write(tmp_path / "child" / "pyproject.toml", _SETTINGS)
        _write(tmp_path / "child" / "app.py", _ONE_FINDING)
        assert main(["--update-baseline", str(tmp_path)]) == 0
        assert _counts(tmp_path / "child" / ".repostyle-baseline.json") == {
            "app.py": {"RS029": 1}
        }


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

    def test_DestinationThatIsNotAFile_WritesNothing(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _write(tmp_path / "pyproject.toml", _SETTINGS)
        _write(tmp_path / "app.py", _ONE_FINDING)
        os.mkfifo(tmp_path / ".repostyle-baseline.json")
        assert main(["--update-baseline", str(tmp_path)]) == 2
        assert "it is not a regular file" in capsys.readouterr().err

    def test_SymlinkToAFile_IsWrittenThrough(self, tmp_path: Path) -> None:
        _write(tmp_path / "pyproject.toml", _SETTINGS)
        _write(tmp_path / "app.py", _ONE_FINDING)
        target = tmp_path / "kept.json"
        _write(target, "{}\n")
        link = tmp_path / ".repostyle-baseline.json"
        link.symlink_to(target)
        assert main(["--write-baseline", str(tmp_path)]) == 0
        assert link.is_symlink()
        assert _counts(target) == {"app.py": {"RS029": 1}}

    def test_FailedSave_LeavesTheOldBaselineWhole(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _write(tmp_path / "pyproject.toml", _SETTINGS)
        _write(tmp_path / "app.py", "VALUE = 1\n")
        assert main(["--write-baseline", str(tmp_path)]) == 0
        baseline = tmp_path / ".repostyle-baseline.json"
        before = baseline.read_bytes()
        _write(tmp_path / "app.py", _ONE_FINDING)

        def failing_replace(*_: object) -> None:
            raise OSError(28, "No space left on device")

        monkeypatch.setattr(os, "replace", failing_replace)
        _ = capsys.readouterr()
        assert main(["--write-baseline", str(tmp_path)]) == 2
        assert f"cannot write {baseline}" in capsys.readouterr().err
        assert baseline.read_bytes() == before
        assert sorted(path.name for path in tmp_path.iterdir()) == [
            ".repostyle-baseline.json",
            "app.py",
            "pyproject.toml",
        ]

    def test_RewrittenBaseline_KeepsItsMode(self, tmp_path: Path) -> None:
        _write(tmp_path / "pyproject.toml", _SETTINGS)
        _write(tmp_path / "app.py", _ONE_FINDING)
        assert main(["--write-baseline", str(tmp_path)]) == 0
        baseline = tmp_path / ".repostyle-baseline.json"
        baseline.chmod(0o640)
        assert main(["--update-baseline", str(tmp_path)]) == 0
        assert baseline.stat().st_mode & 0o777 == 0o640

    def test_NewBaseline_IsNotPrivate(self, tmp_path: Path) -> None:
        _write(tmp_path / "pyproject.toml", _SETTINGS)
        _write(tmp_path / "app.py", _ONE_FINDING)
        assert main(["--write-baseline", str(tmp_path)]) == 0
        mode = (tmp_path / ".repostyle-baseline.json").stat().st_mode & 0o777
        assert mode == (tmp_path / "app.py").stat().st_mode & 0o777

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
