import json
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from repostyle.cli import main
from repostyle.projects import resolve_projects
from repostyle.rules import check_source_module_size
from repostyle.runner import find_config_file, load_config

_HELPER_MODULE = (
    '__all__ = ["run"]\n\n\ndef helper():\n    return 1\n\n\n'
    + "def run():\n    return helper()\n"
)
_ACRONYM_SOURCE = "\n\nif True:\n    class FhirClient: ...\n"
_UNDERWRAPPED_DOCSTRING = 'def f():\n    """Summary.\n\n    aaa\n    bbb\n    """\n'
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

    def test_MemberWithoutSettings_ScansFromTheArgument(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Config files without settings bound no package scan."""
        if find_config_file(tmp_path) is not None:
            pytest.skip("temp tree has an ancestor config file")
        _ = (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        (tmp_path / "pkg").mkdir()
        _ = (tmp_path / "pkg" / "pyproject.toml").write_text(
            "[project]\n", encoding="utf-8"
        )
        _ = (tmp_path / "pkg" / "app.py").write_text(_HELPER_MODULE, encoding="utf-8")
        _ = (tmp_path / "caller.py").write_text(_HELPER_CALLER, encoding="utf-8")
        _, out = _lint(capsys, tmp_path)
        assert "RS029 'helper'" not in out


class TestFixAndBaseline:
    @_ORDERS
    def test_Fix_AppliesOnlyEachProjectsFixers(
        self, tmp_path: Path, order: tuple[str, str]
    ) -> None:
        _write_config(tmp_path / "alpha", 'select = ["RS009"]\n')
        _write_config(tmp_path / "beta", 'select = ["RS029"]\n')
        for name in order:
            _ = (tmp_path / name / "doc.py").write_text(
                _UNDERWRAPPED_DOCSTRING, encoding="utf-8"
            )
        _ = main(["--fix", *(str(tmp_path / name) for name in order)])
        alpha = (tmp_path / "alpha" / "doc.py").read_text(encoding="utf-8")
        beta = (tmp_path / "beta" / "doc.py").read_text(encoding="utf-8")
        assert alpha != _UNDERWRAPPED_DOCSTRING
        assert beta == _UNDERWRAPPED_DOCSTRING

    def test_WriteBaseline_CountsEachProjectWithItsOwnRules(
        self, tmp_path: Path
    ) -> None:
        outer = tmp_path / "outer"
        inner = outer / "inner"
        _write_config(outer, 'select = ["RS029"]\n')
        _write_config(inner, 'select = ["RS009"]\n')
        _ = (outer / "app.py").write_text(_HELPER_MODULE, encoding="utf-8")
        _ = (inner / "app.py").write_text(
            _HELPER_MODULE + "\n\n" + _UNDERWRAPPED_DOCSTRING, encoding="utf-8"
        )
        assert main(["--write-baseline", str(outer)]) == 0
        written = json.loads(
            (outer / ".repostyle-baseline.json").read_text(encoding="utf-8")
        )
        assert written["rules"] == ["RS009", "RS029"]
        assert written["counts"] == {
            "app.py": {"RS029": 1},
            "inner/app.py": {"RS009": 1},
        }

    def test_WriteBaselineOverNoFiles_RecordsTheConfiguredRules(
        self, tmp_path: Path
    ) -> None:
        _write_config(tmp_path, 'select = ["RS029"]\n')
        (tmp_path / "empty").mkdir()
        assert main(["--write-baseline", str(tmp_path / "empty")]) == 0
        written = json.loads(
            (tmp_path / ".repostyle-baseline.json").read_text(encoding="utf-8")
        )
        assert written["rules"] == ["RS029"]


class TestProjectBoundaries:
    def test_OuterExclude_LeavesNestedProjectFilesLinted(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """An outer `exclude` glob does not reach into a nested project."""
        outer = tmp_path / "outer"
        inner = outer / "inner"
        _write_config(outer, 'select = ["RS001"]\nexclude = ["inner/src/*"]\n')
        _write_config(inner, 'select = ["RS001"]\n')
        (inner / "src").mkdir()
        _ = (inner / "src" / "x.py").write_text(_ACRONYM_SOURCE, encoding="utf-8")
        exit_code, out = _lint(capsys, outer)
        assert exit_code == 1
        assert f"{inner / 'src' / 'x.py'}:4:5: error: RS001" in out

    def test_SymlinkIntoSiblingProject_AddsNoReferences(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _write_config(tmp_path / "alpha", 'select = ["RS029"]\nerror = ["RS029"]\n')
        _write_config(tmp_path / "beta", 'select = ["RS029"]\n')
        target = tmp_path / "alpha" / "app.py"
        _ = target.write_text(_HELPER_MODULE, encoding="utf-8")
        caller = tmp_path / "beta" / "caller.py"
        _ = caller.write_text(_HELPER_CALLER, encoding="utf-8")
        (tmp_path / "alpha" / "link.py").symlink_to(caller)
        exit_code, out = _lint(capsys, target)
        assert exit_code == 1
        assert f"{target}:4:1: error: RS029" in out

    def test_SymlinkToConfiglessFile_GetsTheSameRulesEitherWay(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A link takes its target's rules, however the run names it."""
        if find_config_file(tmp_path) is not None:
            pytest.skip("temp tree has an ancestor config file")
        project = tmp_path / "project"
        _write_config(project, 'select = ["RS029"]\n')
        (tmp_path / "loose").mkdir()
        target = tmp_path / "loose" / "t.py"
        _ = target.write_text(_ACRONYM_SOURCE, encoding="utf-8")
        link = project / "link.py"
        link.symlink_to(target)
        _, directory_out = _lint(capsys, project)
        _, file_out = _lint(capsys, link)
        assert directory_out == file_out
        assert f"{link}:4:5: error: RS001" in file_out

    @pytest.mark.parametrize("first", ["file", "directory"])
    def test_OverlappingConfiglessArguments_ScanTheWidestTree(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], first: str
    ) -> None:
        if find_config_file(tmp_path) is not None:
            pytest.skip("temp tree has an ancestor config file")
        (tmp_path / "sub").mkdir()
        target = tmp_path / "sub" / "app.py"
        _ = target.write_text(_HELPER_MODULE, encoding="utf-8")
        _ = (tmp_path / "caller.py").write_text(_HELPER_CALLER, encoding="utf-8")
        paths = (target, tmp_path) if first == "file" else (tmp_path, target)
        _, out = _lint(capsys, *paths)
        assert "RS029 'helper'" not in out

    def test_BatchUnderOneConfig_ScansItsRootOnce(self, tmp_path: Path) -> None:
        """Files in many directories under one config share one scan."""
        _ = (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        paths: list[Path] = []
        for index in range(8):
            directory = tmp_path / f"pkg{index}"
            directory.mkdir()
            path = directory / "mod.py"
            _ = path.write_text("x = 1\n", encoding="utf-8")
            paths.append(path)
        projects = resolve_projects(paths, paths)
        assert [project.root for project in projects] == [tmp_path.resolve()]

    def test_ManyDirectories_ReadTheConfigOnce(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_config(tmp_path, 'select = ["RS029"]\n')
        for index in range(200):
            directory = tmp_path / f"pkg{index}"
            directory.mkdir()
            _ = (directory / "mod.py").write_text("x = 1\n", encoding="utf-8")
        parses: list[str] = []
        loads = tomllib.loads

        def counting_loads(text: str) -> dict[str, Any]:
            parses.append(text)
            return loads(text)

        monkeypatch.setattr(tomllib, "loads", counting_loads)
        assert main([str(tmp_path)]) == 0
        assert len(parses) < 10

    def test_NonUtf8Config_FailsAtStartup(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        config = tmp_path / "pyproject.toml"
        _ = config.write_bytes(b'[tool.repostyle]\nselect = ["RS001"]\n# \xff\n')
        target = tmp_path / "x.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        exit_code = main([str(target)])
        captured = capsys.readouterr()
        assert exit_code == 2
        assert captured.err == (
            f"repostyle: cannot read {config}: it is not valid UTF-8\n"
        )
        assert captured.out == ""


class TestConfigReads:
    def test_NestedGitignoreNamingItsRoot_KeepsTheProjectWalked(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A project's own `.gitignore` reaches only what lies below it."""
        sdk = tmp_path / "outer" / "sdk"
        _write_config(tmp_path / "outer", 'select = ["RS001"]\n')
        _write_config(sdk, 'select = ["RS001"]\nrespect-gitignore = true\n')
        _ = (sdk / ".gitignore").write_text("sdk/\n", encoding="utf-8")
        _ = (sdk / "x.py").write_text(_ACRONYM_SOURCE, encoding="utf-8")
        exit_code, out = _lint(capsys, tmp_path / "outer")
        assert exit_code == 1
        assert f"{sdk / 'x.py'}:4:5: error: RS001" in out

    def test_NonUtf8AncestorConfig_FailsAtStartup(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        config = tmp_path / "pyproject.toml"
        _ = config.write_bytes(b"[tool.repostyle]\n# \xff\n")
        member = tmp_path / "member"
        member.mkdir()
        _ = (member / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        _ = (member / "x.py").write_text("x = 1\n", encoding="utf-8")
        exit_code = main([str(member / "x.py")])
        captured = capsys.readouterr()
        assert exit_code == 2
        assert captured.err == (
            f"repostyle: cannot read {config}: it is not valid UTF-8\n"
        )

    def test_SecondRun_ReadsTheEditedConfig(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _write_config(tmp_path, 'select = ["RS001"]\n')
        target = tmp_path / "x.py"
        _ = target.write_text(_ACRONYM_SOURCE, encoding="utf-8")
        first, _ = _lint(capsys, target)
        _write_config(tmp_path, 'select = ["RS001"]\nexclude = ["x.py"]\n')
        second, out = _lint(capsys, target)
        assert (first, second, out) == (1, 0, "")

    def test_SecondResolve_SeesANewProject(self, tmp_path: Path) -> None:
        _write_config(tmp_path, 'select = ["RS001"]\n')
        inner = tmp_path / "inner"
        inner.mkdir()
        target = inner / "x.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        before = resolve_projects([target], [target])
        _write_config(inner, 'select = ["RS029"]\n')
        after = resolve_projects([target], [target])
        assert [project.root for project in before] == [tmp_path.resolve()]
        assert [project.root for project in after] == [inner.resolve()]
        assert after[0].enabled == {"RS029"}

    def test_UnreadableConfigInSkippedDirectory_IsNotRead(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _write_config(tmp_path, 'select = ["RS001"]\n')
        venv = tmp_path / ".venv"
        venv.mkdir()
        _ = (venv / "pyproject.toml").write_bytes(b"# \xff\n")
        _ = (venv / "x.py").write_text(_ACRONYM_SOURCE, encoding="utf-8")
        _ = (tmp_path / "x.py").write_text("x = 1\n", encoding="utf-8")
        assert _lint(capsys, tmp_path) == (0, "")

    def test_ArgumentSpellings_ShareTheWidestScan(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Relative and absolute spellings of one tree group together."""
        if find_config_file(tmp_path) is not None:
            pytest.skip("temp tree has an ancestor config file")
        monkeypatch.chdir(tmp_path)
        (tmp_path / "sub").mkdir()
        _ = (tmp_path / "sub" / "app.py").write_text(_HELPER_MODULE, encoding="utf-8")
        _ = (tmp_path / "caller.py").write_text(_HELPER_CALLER, encoding="utf-8")
        _, out = _lint(capsys, Path("sub/app.py"), tmp_path)
        assert "RS029 'helper'" not in out


class TestFileCaches:
    def test_SecondRun_ReadsAnEditedAcronymList(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _write_config(tmp_path, 'select = ["RS001"]\n')
        target = tmp_path / "x.py"
        _ = target.write_text("class UidValidator: ...\n", encoding="utf-8")
        first = _lint(capsys, target)
        _write_config(tmp_path, 'select = ["RS001"]\nacronyms-extra = ["UID"]\n')
        second, out = _lint(capsys, target)
        assert first == (0, "")
        assert second == 1
        assert f"{target}:1:1: error: RS001" in out

    def test_SecondRun_ReadsAnEditedGitignore(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _write_config(tmp_path, 'select = ["RS001"]\nrespect-gitignore = true\n')
        _ = (tmp_path / ".gitignore").write_text("# none\n", encoding="utf-8")
        (tmp_path / "gen").mkdir()
        _ = (tmp_path / "gen" / "x.py").write_text(_ACRONYM_SOURCE, encoding="utf-8")
        first, _ = _lint(capsys, tmp_path)
        _ = (tmp_path / ".gitignore").write_text("gen/\n", encoding="utf-8")
        assert (first, _lint(capsys, tmp_path)) == (1, (0, ""))

    def test_WorkerThread_ReadsTheEditedConfig(self, tmp_path: Path) -> None:
        config = tmp_path / "pyproject.toml"
        _write_config(tmp_path, 'select = ["RS001"]\n')
        assert load_config(config) == {"select": ["RS001"]}
        _write_config(tmp_path, 'select = ["RS001", "RS029"]\n')
        with ThreadPoolExecutor(max_workers=1) as pool:
            seen = pool.submit(load_config, config).result()
        assert seen == {"select": ["RS001", "RS029"]}

    def test_DirectRuleCalls_ParseTheConfigOnce(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _write_config(tmp_path, "max-source-file-lines = 400\n")
        target = tmp_path / "x.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        parses: list[str] = []
        loads = tomllib.loads

        def counting_loads(text: str) -> dict[str, Any]:
            parses.append(text)
            return loads(text)

        monkeypatch.setattr(tomllib, "loads", counting_loads)
        findings = [
            list(check_source_module_size(target, "x = 1\n")) for _ in range(500)
        ]
        assert findings == [[]] * 500
        assert len(parses) == 1

    def test_UnreadableConfig_FailsEveryRun(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _ = (tmp_path / "pyproject.toml").write_bytes(b"[tool.repostyle]\n# \xff\n")
        target = tmp_path / "x.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        assert [main([str(target)]), main([str(target)])] == [2, 2]
        assert capsys.readouterr().err.count("is not valid UTF-8") == 2

    def test_OptedOutBaselineWrite_RefusesBeforeScanning(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The refusal comes before the package scan reads the wider tree."""
        _write_config(tmp_path, "baseline = false\n")
        (tmp_path / "sub").mkdir()
        _ = (tmp_path / "sub" / "x.py").write_text("x = 1\n", encoding="utf-8")
        (tmp_path / "other").mkdir()
        _ = (tmp_path / "other" / "pyproject.toml").write_bytes(b"# \xff\n")
        exit_code = main(["--write-baseline", str(tmp_path / "sub")])
        err = capsys.readouterr().err
        assert exit_code == 2
        assert "baseline = false" in err
        assert "not valid UTF-8" not in err


def _lint(capsys: pytest.CaptureFixture[str], *paths: Path) -> tuple[int, str]:
    """Runs one lint over `paths` and returns its exit code and stdout."""
    exit_code = main(["--no-explain-hint", *(str(path) for path in paths)])
    return exit_code, capsys.readouterr().out


def _write_config(directory: Path, settings: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    _ = (directory / "pyproject.toml").write_text(
        f"[tool.repostyle]\n{settings}", encoding="utf-8"
    )
