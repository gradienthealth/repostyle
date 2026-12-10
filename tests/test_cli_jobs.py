import os
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

from repostyle.baseline import DEFAULT_BASELINE_NAME
from repostyle.cli import main

# Enough files that `--jobs` above 1 starts worker processes
_FILE_COUNT = 20

# One per-file finding (RS001), one fixable one (RS005), and one from a
# whole-package rule (RS029), so a run merges both phases; each module names
# its own helper, so no module uses another's.
_TEMPLATE = """\
__all__ = ["run"]


class FhirClient:
    \"\"\"Wraps ``client``.\"\"\"


def helper_{number}():
    return 1


def run():
    return helper_{number}()
"""

# A fixture exposes a file literal that RS081 annotates when it is fixed, and
# the test restates the literal, which RS060 reads across the two files.
_CONFTEST = """\
from pathlib import Path

import pytest

FILE = Path("x")


@pytest.fixture
def input_path():
    return FILE
"""

_TEST_INPUT = """\
def test_value(input_path):
    assert input_path.read_text() == "x"
"""

_SELECT = '["RS001", "RS005", "RS029"]'

_IMPORT_MAIN = "from repostyle.cli import main\n"

# A per-file finding (RS001) and a package one (RS029), which only the second
# of two sibling projects promotes to an error; each module names its own
# helper, so no module uses another's.
_SIBLING_MODULE = """\
__all__ = ["run"]


def helper_{number}():
    return 1


def run():
    return helper_{number}()


if True:
    class FhirClient: ...
"""


class TestJobs:
    def test_ManyFiles_WorkersPrintWhatASerialRunPrints(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        _ = _write_tree(tmp_path)
        serial_code = main(["--jobs", "1", str(tmp_path)])
        serial = capsys.readouterr()
        parallel_code = main(["--jobs", "2", str(tmp_path)])
        parallel = capsys.readouterr()
        assert parallel_code == serial_code == 1
        assert parallel.out == serial.out
        assert parallel.err == serial.err
        assert parallel.out.count("RS001") == _FILE_COUNT
        assert parallel.out.count("RS029") == _FILE_COUNT

    def test_FixWithJobs_RewritesEachFileAndListsThemInOrder(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        modules = _write_tree(tmp_path)
        exit_code = main(["--fix", "--jobs", "2", str(tmp_path)])
        captured = capsys.readouterr()
        listed = ", ".join(str(module) for module in modules)
        assert exit_code == 1
        assert f"repostyle: fixed {listed}; review and re-stage" in captured.err
        assert "RS005" not in captured.out
        assert all("``" not in m.read_text(encoding="utf-8") for m in modules)

    def test_FixWithJobs_LintsATestAfterItsConftestIsFixed(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A test's findings read its conftest, which an earlier path fixes."""
        serial, parallel = tmp_path / "serial", tmp_path / "parallel"
        arguments = ["conftest.py", "test_input.py"]
        arguments += [f"empty{number:02}.py" for number in range(14)]
        for project in (serial, parallel):
            project.mkdir()
            _ = (project / "pyproject.toml").write_text(
                '[tool.repostyle]\nselect = ["RS060", "RS081"]\n', encoding="utf-8"
            )
            _ = (project / "conftest.py").write_text(_CONFTEST, encoding="utf-8")
            _ = (project / "test_input.py").write_text(_TEST_INPUT, encoding="utf-8")
            for name in arguments[2:]:
                (project / name).touch()
        monkeypatch.chdir(serial)
        serial_code = main(["--fix", "--jobs", "1", *arguments])
        serial_out = capsys.readouterr().out
        monkeypatch.chdir(parallel)
        parallel_code = main(["--fix", "--jobs", "2", *arguments])
        assert parallel_code == serial_code
        assert capsys.readouterr().out == serial_out

    def test_FixWithJobsFailingMidRun_LeavesLaterFilesUntouched(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Writing the first file's fix raises, as a read-only file would."""
        _ = (tmp_path / "pyproject.toml").write_text(
            '[tool.repostyle]\nselect = ["RS005"]\n', encoding="utf-8"
        )
        modules = [tmp_path / f"mod{number:02}.py" for number in range(16)]
        for module in modules:
            _ = module.write_text('"""Wraps ``client``."""\n', encoding="utf-8")
        write_text = Path.write_text

        def refusing_first(path: Path, data: str, encoding: str | None = None) -> int:
            if path == modules[0]:
                raise PermissionError(path)
            return write_text(path, data, encoding=encoding)

        monkeypatch.setattr(Path, "write_text", refusing_first)
        with pytest.raises(PermissionError):
            _ = main(["--fix", "--jobs", "2", *map(str, modules)])
        assert all("``" in m.read_text(encoding="utf-8") for m in modules)

    def test_ScriptFromStandardInput_LintsWithoutWorkers(self, tmp_path: Path) -> None:
        """A spawned worker cannot import a script read from standard input."""
        _ = _write_tree(tmp_path)
        script = f"{_IMPORT_MAIN}raise SystemExit(main(['--jobs', '2', '.']))\n"
        result = _run_python(tmp_path, "-", stdin=script)
        assert result.returncode == 1
        assert result.stdout.count("RS001") == _FILE_COUNT

    def test_ScriptCallingMainUnguarded_LintsWithoutWorkers(
        self, tmp_path: Path
    ) -> None:
        """A worker would re-run the script, so `main` lints in one process."""
        _ = _write_tree(tmp_path)
        script = tmp_path / "lint.py"
        _ = script.write_text(
            f"{_IMPORT_MAIN}raise SystemExit(main(['.']))\n", encoding="utf-8"
        )
        result = _run_python(tmp_path, str(script))
        assert result.returncode == 1
        assert result.stdout.count("RS001") == _FILE_COUNT
        assert result.stderr == _run_cli(tmp_path, "--jobs", "1", ".").stderr

    def test_ConsoleEntry_PrintsWhatASerialRunPrints(self, tmp_path: Path) -> None:
        """`python -m repostyle.cli` uses workers when given no `--jobs`."""
        _ = _write_tree(tmp_path)
        default = _run_cli(tmp_path, ".")
        serial = _run_cli(tmp_path, "--jobs", "1", ".")
        assert default.returncode == serial.returncode == 1
        assert default.stdout == serial.stdout
        assert default.stderr == serial.stderr

    def test_ContextAwareWarnings_CallerFilterTurnsWarningsIntoParseFailures(
        self, tmp_path: Path
    ) -> None:
        """Context-aware filters are missing from `warnings.filters`."""
        _ = _write_tree(tmp_path, extra="regex = '\\d'\n", select='["RS001"]')
        script = (
            f"import warnings\n{_IMPORT_MAIN}"
            + "with warnings.catch_warnings():\n"
            + "    warnings.simplefilter('error', SyntaxWarning)\n"
            + "    code = main(['--jobs', '2', '.'])\n"
            + "raise SystemExit(code)\n"
        )
        result = _run_python(tmp_path, "-X", "context_aware_warnings=1", "-c", script)
        assert result.returncode == 1
        assert result.stdout.count("parse-error") == _FILE_COUNT

    def test_ContextAwareWarnings_WriteBaselineRefusesParseFailures(
        self, tmp_path: Path
    ) -> None:
        _ = _write_tree(tmp_path, extra="regex = '\\d'\n", select='["RS001"]')
        script = (
            f"import warnings\n{_IMPORT_MAIN}"
            + "with warnings.catch_warnings():\n"
            + "    warnings.simplefilter('error', SyntaxWarning)\n"
            + "    code = main(['--write-baseline', '--jobs', '2', '.'])\n"
            + "raise SystemExit(code)\n"
        )
        result = _run_python(tmp_path, "-X", "context_aware_warnings=1", "-c", script)
        assert result.returncode == 2
        assert "does not parse, so no baseline was written" in result.stderr
        assert not (tmp_path / DEFAULT_BASELINE_NAME).exists()

    def test_FilterCategoryInGuardedMain_LintsWithoutWorkers(
        self, tmp_path: Path
    ) -> None:
        """A worker skips the `__main__` guard, so it lacks the category."""
        _ = _write_tree(tmp_path)
        script = tmp_path / "lint.py"
        _ = script.write_text(
            f"import warnings\n{_IMPORT_MAIN}"
            + "if __name__ == '__main__':\n"
            + "    class Custom(Warning): ...\n"
            + "    warnings.simplefilter('ignore', Custom)\n"
            + "    raise SystemExit(main(['--jobs', '2', '.']))\n",
            encoding="utf-8",
        )
        result = _run_python(tmp_path, str(script))
        assert result.returncode == 1
        assert result.stdout.count("RS001") == _FILE_COUNT

    def test_FilterCategoryFromReloadedModule_LintsWithoutWorkers(
        self, tmp_path: Path
    ) -> None:
        """A reload rebinds the category, so the filter cannot pickle."""
        _ = _write_tree(tmp_path)
        script = (
            f"import getpass, importlib, warnings\n{_IMPORT_MAIN}"
            + "warnings.simplefilter('ignore', getpass.GetPassWarning)\n"
            + "importlib.reload(getpass)\n"
            + "raise SystemExit(main(['--jobs', '2', '.']))\n"
        )
        result = _run_python(tmp_path, "-c", script)
        assert result.returncode == 1
        assert result.stdout.count("RS001") == _FILE_COUNT

    def test_InvalidEscapes_WorkersPrintTheSerialRunsFindings(
        self, tmp_path: Path
    ) -> None:
        """A file that warns as it parses lints the same in a worker."""
        _ = _write_tree(tmp_path, extra="regex = '\\d'\n")
        serial = _run_cli(tmp_path, "--jobs", "1", ".")
        parallel = _run_cli(tmp_path, "--jobs", "2", ".")
        assert parallel.returncode == serial.returncode == 1
        assert parallel.stdout == serial.stdout
        assert "parse-error" not in parallel.stdout

    def test_CallerTurnsSyntaxWarningIntoError_WorkersReportTheParseFailures(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Workers lint under the caller's filters, set in code, not by `-W`.

        RS001 is the only rule, so this process never parses a file itself.
        """
        _ = _write_tree(tmp_path, extra="regex = '\\d'\n", select='["RS001"]')
        with warnings.catch_warnings():
            warnings.simplefilter("error", SyntaxWarning)
            serial_code = main(["--jobs", "1", str(tmp_path)])
            serial = capsys.readouterr()
            parallel_code = main(["--jobs", "2", str(tmp_path)])
            parallel = capsys.readouterr()
        assert parallel_code == serial_code == 1
        assert parallel.out == serial.out
        assert parallel.out.count("parse-error") == _FILE_COUNT

    def test_WarningsAsErrorsOption_ReachesTheWorkers(self, tmp_path: Path) -> None:
        _ = _write_tree(tmp_path, extra="regex = '\\d'\n")
        result = _run_cli(tmp_path, "--jobs", "2", ".", warnings="error::SyntaxWarning")
        assert result.returncode == 1
        assert result.stdout.count("parse-error") == _FILE_COUNT

    def test_WriteBaselineWithWorkers_WritesTheSerialBaseline(
        self, tmp_path: Path
    ) -> None:
        _ = _write_tree(tmp_path)
        assert main(["--write-baseline", "--jobs", "1", str(tmp_path)]) == 0
        serial = (tmp_path / DEFAULT_BASELINE_NAME).read_text(encoding="utf-8")
        assert main(["--write-baseline", "--jobs", "2", str(tmp_path)]) == 0
        parallel = (tmp_path / DEFAULT_BASELINE_NAME).read_text(encoding="utf-8")
        assert parallel == serial

    def test_WriteBaselineWithWorkers_RefusesAnUnparsableFile(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        modules = _write_tree(tmp_path)
        _ = modules[3].write_text("def broken(:\n", encoding="utf-8")
        exit_code = main(["--write-baseline", "--jobs", "2", str(tmp_path)])
        assert exit_code == 2
        assert capsys.readouterr().err == (
            f"repostyle: {modules[3]} does not parse, so no baseline was written\n"
        )
        assert not (tmp_path / DEFAULT_BASELINE_NAME).exists()

    @pytest.mark.parametrize("mode", ["--write-baseline", "--update-baseline"])
    def test_SiblingProjects_WorkersWriteEachSerialBaseline(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], mode: str
    ) -> None:
        """Each project's baseline is built from the workers' results."""
        alpha, beta = tmp_path / "alpha", tmp_path / "beta"
        settings = {
            alpha: 'select = ["RS029"]\n',
            beta: 'select = ["RS001", "RS029"]\nerror = ["RS029"]\n',
        }
        for project, table in settings.items():
            project.mkdir()
            _ = (project / "pyproject.toml").write_text(
                f"[tool.repostyle]\n{table}", encoding="utf-8"
            )
            for number in range(_FILE_COUNT // 2):
                module = project / f"app_{number:02}.py"
                _ = module.write_text(
                    _SIBLING_MODULE.format(number=number), encoding="utf-8"
                )
        baselines = [alpha / DEFAULT_BASELINE_NAME, beta / DEFAULT_BASELINE_NAME]
        serial_code = main([mode, "--jobs", "1", str(beta), str(alpha)])
        serial_err = capsys.readouterr().err
        serial = [path.read_bytes() for path in baselines]
        for path in baselines:
            path.unlink()
        parallel_code = main([mode, "--jobs", "2", str(beta), str(alpha)])
        assert parallel_code == serial_code == 0
        assert capsys.readouterr().err == serial_err
        assert [path.read_bytes() for path in baselines] == serial
        assert b"RS001" in serial[1]
        assert b"RS001" not in serial[0]

    @pytest.mark.parametrize("jobs", ["1", "2"])
    def test_SharedBaselineDestination_RefusesBeforeLintingAFile(
        self, tmp_path: Path, jobs: str
    ) -> None:
        """No file is linted, so no `SyntaxWarning` prints."""
        for name in ("alpha", "beta"):
            _write_project(
                tmp_path / name,
                'select = ["RS001"]\nbaseline = "../shared.json"\n',
                'value = "\\q"\n',
                count=_FILE_COUNT // 2,
            )
        result = _run_cli(tmp_path, "--write-baseline", "--jobs", jobs, "alpha", "beta")
        assert result.returncode == 2
        assert result.stderr == (
            f"repostyle: {tmp_path / 'alpha' / 'pyproject.toml'} and "
            + f"{tmp_path / 'beta' / 'pyproject.toml'} both keep their baseline "
            + f"in {tmp_path / 'beta' / '..' / 'shared.json'}, so neither was "
            + "written\n"
        )
        assert not (tmp_path / "shared.json").exists()

    def test_UnresolvedDiffBase_RefusesBeforeLintingAFile(self, tmp_path: Path) -> None:
        _write_project(tmp_path, 'select = ["RS001"]\n', 'value = "\\q"\n')
        result = _run_cli(
            tmp_path, "--diff", "--diff-base", "no-such-ref", "--jobs", "2", "."
        )
        assert result.returncode == 2
        assert [line.split(";")[0] for line in result.stderr.splitlines()] == [
            "repostyle: --diff is deprecated and will be removed in a later release",
            "repostyle: --diff cannot resolve no-such-ref",
        ]

    @pytest.mark.parametrize("jobs", ["1", "2"])
    def test_FirstProjectDoesNotParse_RefusesTheBaselineWrite(
        self, tmp_path: Path, jobs: str
    ) -> None:
        """One process stops at the first project that does not parse."""
        _write_project(tmp_path / "alpha", 'select = ["RS001"]\n', "VALUE = 1\n")
        _ = (tmp_path / "alpha" / "broken.py").write_text("def (\n", encoding="utf-8")
        _write_project(tmp_path / "beta", 'select = ["RS001"]\n', 'value = "\\q"\n')
        result = _run_cli(tmp_path, "--write-baseline", "--jobs", jobs, "alpha", "beta")
        refusal = (
            f"repostyle: {Path('alpha') / 'broken.py'} does not parse, so no "
            + "baseline was written\n"
        )
        assert result.returncode == 2
        assert result.stderr.endswith(refusal)
        assert jobs != "1" or result.stderr == refusal
        assert list(tmp_path.rglob(DEFAULT_BASELINE_NAME)) == []

    def test_SiblingProjects_WorkersPrintWhatASerialRunPrints(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A worker lints each file with its own project's rules."""
        alpha, beta = tmp_path / "alpha", tmp_path / "beta"
        settings = {
            alpha: 'select = ["RS029"]\n',
            beta: 'select = ["RS001", "RS029"]\nerror = ["RS029"]\n',
        }
        for project, table in settings.items():
            project.mkdir()
            _ = (project / "pyproject.toml").write_text(
                f"[tool.repostyle]\n{table}", encoding="utf-8"
            )
            for number in range(_FILE_COUNT // 2):
                module = project / f"app_{number:02}.py"
                _ = module.write_text(
                    _SIBLING_MODULE.format(number=number), encoding="utf-8"
                )
        arguments = [str(beta), str(alpha)]
        serial_code = main(["--jobs", "1", *arguments])
        serial = capsys.readouterr()
        parallel_code = main(["--jobs", "2", *arguments])
        parallel = capsys.readouterr()
        assert parallel_code == serial_code == 1
        assert parallel.out == serial.out
        assert parallel.err == serial.err
        assert parallel.out.count(f"{alpha}{os.sep}") == _FILE_COUNT // 2
        assert parallel.out.count(": warning: RS029") == _FILE_COUNT // 2
        assert parallel.out.count(": error: RS029") == _FILE_COUNT // 2
        assert parallel.out.count(": error: RS001") == _FILE_COUNT // 2
        assert parallel.out.index(str(beta)) < parallel.out.index(str(alpha))

    @pytest.mark.parametrize("value", ["0", "-2", "many"])
    def test_JobsNotAPositiveInteger_ExitsWithUsageError(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], value: str
    ) -> None:
        with pytest.raises(SystemExit) as raised:
            _ = main(["--jobs", value, str(tmp_path)])
        assert raised.value.code == 2
        assert f"--jobs: expected a positive integer, got '{value}'" in (
            capsys.readouterr().err
        )


def _run_cli(
    directory: Path, *arguments: str, warnings: str = ""
) -> subprocess.CompletedProcess[str]:
    """Runs the CLI in a new process, under a `-W` option when one is given."""
    options = ["-W", warnings] if warnings else []
    return _run_python(directory, *options, "-m", "repostyle.cli", *arguments)


def _run_python(
    directory: Path, *arguments: str, stdin: str = ""
) -> subprocess.CompletedProcess[str]:
    """Runs this Python in `directory`, reading `stdin` as input."""
    return subprocess.run(
        [sys.executable, *arguments],
        input=stdin,
        cwd=directory,
        env=_environment(),
        capture_output=True,
        text=True,
        check=False,
    )


def _environment() -> dict[str, str]:
    """Returns this process's environment for a child, with its import path.

    The child gets no `PYTHONWARNINGS`, so it runs under the default warning
    filters plus any `-W` option the test passes.
    """
    inherited = {k: v for k, v in os.environ.items() if k != "PYTHONWARNINGS"}
    return {**inherited, "PYTHONPATH": os.pathsep.join(sys.path)}


def _write_project(
    directory: Path, table: str, source: str, count: int = _FILE_COUNT
) -> None:
    """Writes a project of `count` modules that each hold `source`."""
    directory.mkdir(parents=True, exist_ok=True)
    _ = (directory / "pyproject.toml").write_text(
        f"[tool.repostyle]\n{table}", encoding="utf-8"
    )
    for number in range(count):
        _ = (directory / f"m{number:02}.py").write_text(source, encoding="utf-8")


def _write_tree(tmp_path: Path, extra: str = "", select: str = _SELECT) -> list[Path]:
    """Writes a project of `_FILE_COUNT` modules and returns them in order."""
    _ = (tmp_path / "pyproject.toml").write_text(
        f"[tool.repostyle]\nselect = {select}\n", encoding="utf-8"
    )
    modules = [tmp_path / f"mod_{number:02}.py" for number in range(_FILE_COUNT)]
    for number, module in enumerate(modules):
        source = _TEMPLATE.format(number=number) + extra
        _ = module.write_text(source, encoding="utf-8")
    return modules
