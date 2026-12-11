import errno
import multiprocessing.context
import sys
from pathlib import Path
from typing import NamedTuple

import pytest

from repostyle.baseline import DEFAULT_BASELINE_NAME
from repostyle.cli import main
from repostyle.rules import PACKAGE_RULE_GROUPS, PACKAGE_RULES

# Enough files that `--jobs` above 1 starts worker processes
_FILE_COUNT = 20

# Enough workers that they run the package rules too
_JOBS = "4"

# Each module repeats an exported enum, which RS075 and RS086 report on one
# line, names a public helper only it uses, which RS029 reports, and returns a
# mutable list, which RS080 reports from the other worker group.
_MODULE = """\
import enum

__all__ = ["Mode", "run"]


class Mode(enum.Enum):
    A = 1
    B = 2


def helper_{number}():{comment}
    return 1


def run() -> list[int]:
    return [helper_{number}()]
"""

_SELECT = '["RS029", "RS075", "RS080", "RS086"]'


class _Run(NamedTuple):
    """What one run of the CLI returned and printed."""

    code: int
    out: str
    err: str


class TestPackageRuleGroups:
    def test_EveryPackageRule_BelongsToExactlyOneGroup(self) -> None:
        grouped = [rule for group in PACKAGE_RULE_GROUPS for rule in group]
        assert sorted(grouped) == sorted(PACKAGE_RULES)


class TestPackageRulesInWorkers:
    def test_GroupsReportingOnOneLine_WorkersPrintWhatASerialRunPrints(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The second module's helper suppresses RS029 on its line."""
        _ = _write_package(tmp_path, _SELECT)
        serial, parallel = _lint_twice(capsys, str(tmp_path))
        assert parallel.code == serial.code == 0
        assert parallel.out == serial.out
        assert parallel.err == serial.err
        assert parallel.out.count(": warning: RS075") == _FILE_COUNT
        assert parallel.out.count(": warning: RS086") == _FILE_COUNT
        assert parallel.out.count(": warning: RS029") == _FILE_COUNT - 1
        assert parallel.out.count(": warning: RS080") == _FILE_COUNT

    def test_PathSubset_WorkersReportOnlyOnThePathsPassed(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A module left out of the run still counts as a use of a helper."""
        modules = _write_package(tmp_path, _SELECT)
        _ = modules[-1].write_text(
            "from app.mod_00 import helper_00\n\n__all__ = []\n\nhelper_00()\n",
            encoding="utf-8",
        )
        serial, parallel = _lint_twice(capsys, *map(str, modules[:16]))
        assert parallel.code == serial.code == 0
        assert parallel.out == serial.out
        assert parallel.out.count(": warning: RS029") == 14
        assert parallel.out.count(": warning: RS075") == 16
        assert parallel.out.count(": warning: RS080") == 16
        assert "mod_16" not in parallel.out

    @pytest.mark.parametrize("count", [15, 16])
    def test_FileCountAtWorkerThreshold_PrintsWhatASerialRunPrints(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str], count: int
    ) -> None:
        _ = _write_package(tmp_path, _SELECT, count=count)
        serial, parallel = _lint_twice(capsys, str(tmp_path))
        assert parallel.code == serial.code == 0
        assert parallel.out == serial.out
        assert parallel.out.count(": warning: RS075") == count

    def test_NestedProjectWithOtherRules_WorkersPrintWhatASerialRunPrints(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The inner project runs only RS086; the outer one skips it."""
        outer = _write_package(tmp_path, '["RS029", "RS075"]', count=10)
        inner = _write_package(tmp_path / "nested", '["RS086"]', count=10)
        serial, parallel = _lint_twice(capsys, str(tmp_path))
        assert parallel.code == serial.code == 0
        assert parallel.out == serial.out
        assert parallel.out.count(": warning: RS075") == len(outer)
        assert parallel.out.count(": warning: RS029") == len(outer) - 1
        assert parallel.out.count(": warning: RS086") == len(inner)

    def test_LinkIntoSiblingProject_WorkersPrintWhatASerialRunPrints(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A file linked into a sibling project prints as it does serially."""
        alpha = _write_package(tmp_path / "alpha", '["RS029", "RS075"]', count=10)
        beta = _write_package(tmp_path / "beta", '["RS086"]', count=10)
        (beta[0].parent / "linked.py").symlink_to(alpha[0])
        serial, parallel = _lint_twice(
            capsys, str(tmp_path / "alpha"), str(tmp_path / "beta")
        )
        assert parallel.code == serial.code == 0
        assert parallel.out == serial.out
        assert parallel.err == serial.err

    def test_SiblingProjectBaselines_WorkersWriteEachSerialBaseline(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        alpha = _write_package(tmp_path / "alpha", _SELECT, count=10)
        beta = _write_package(tmp_path / "beta", '["RS029", "RS075"]', count=10)
        baselines = [
            alpha[0].parent.parent / DEFAULT_BASELINE_NAME,
            beta[0].parent.parent / DEFAULT_BASELINE_NAME,
        ]
        arguments = [str(tmp_path / "alpha"), str(tmp_path / "beta")]
        serial_code = main(["--write-baseline", "--jobs", "1", *arguments])
        serial_err = capsys.readouterr().err
        serial = [path.read_bytes() for path in baselines]
        for path in baselines:
            path.unlink()
        parallel_code = main(["--write-baseline", "--jobs", _JOBS, *arguments])
        assert parallel_code == serial_code == 0
        assert capsys.readouterr().err == serial_err
        assert [path.read_bytes() for path in baselines] == serial
        assert b"RS086" in serial[0]
        assert b"RS086" not in serial[1]

    def test_CallerLiftsTheDigitLimit_WorkersParseTheLongLiteral(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """An unlisted sibling defines `Record` beside a long literal."""
        modules = _write_package(tmp_path, '["RS075"]\nerror = ["RS075"]', count=16)
        for module in modules[1:]:
            _ = module.write_text("VALUE = 1\n", encoding="utf-8")
        _ = modules[0].write_text(
            '__all__ = ["Record"]\n\n\nclass Record: ...\n', encoding="utf-8"
        )
        _ = (modules[0].parent / "sibling.py").write_text(
            f'__all__ = ["Record"]\n\nLIMIT = {"7" * 5000}\n\n\nclass Record: ...\n',
            encoding="utf-8",
        )
        previous = sys.get_int_max_str_digits()
        sys.set_int_max_str_digits(0)
        try:
            serial, parallel = _lint_twice(capsys, *map(str, modules))
        finally:
            sys.set_int_max_str_digits(previous)
        assert parallel.code == serial.code == 1
        assert parallel.out == serial.out
        assert parallel.out.count(": error: RS075") == 1

    def test_WorkerProcessFailingToStart_LintsInThisProcess(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _ = _write_package(tmp_path, _SELECT)
        serial_code = main(["--jobs", "1", str(tmp_path)])
        serial = capsys.readouterr()

        def refuse_start(process: multiprocessing.context.SpawnProcess) -> None:
            raise OSError(errno.EAGAIN, "cannot start", process.name)

        monkeypatch.setattr(multiprocessing.context.SpawnProcess, "start", refuse_start)
        parallel_code = main(["--jobs", _JOBS, str(tmp_path)])
        parallel = capsys.readouterr()
        assert parallel_code == serial_code == 0
        assert parallel.out == serial.out
        assert parallel.err == serial.err


def _lint_twice(
    capsys: pytest.CaptureFixture[str], *arguments: str
) -> tuple[_Run, _Run]:
    """Lints `arguments` with one process, then with `_JOBS` workers."""
    serial_code = main(["--jobs", "1", *arguments])
    serial = capsys.readouterr()
    parallel_code = main(["--jobs", _JOBS, *arguments])
    parallel = capsys.readouterr()
    return (
        _Run(serial_code, serial.out, serial.err),
        _Run(parallel_code, parallel.out, parallel.err),
    )


def _write_package(
    directory: Path, select: str, count: int = _FILE_COUNT
) -> list[Path]:
    """Writes a project whose `app` package holds `count` modules.

    The second module suppresses RS029 on its helper. Returns the modules in
    order.
    """
    package = directory / "app"
    package.mkdir(parents=True)
    _ = (directory / "pyproject.toml").write_text(
        f"[tool.repostyle]\nselect = {select}\n", encoding="utf-8"
    )
    _ = (package / "__init__.py").write_text("", encoding="utf-8")
    modules = [package / f"mod_{number:02}.py" for number in range(count)]
    for number, module in enumerate(modules):
        comment = "  # style: ignore[RS029]" if number == 1 else ""
        source = _MODULE.format(number=f"{number:02}", comment=comment)
        _ = module.write_text(source, encoding="utf-8")
    return modules
