from collections.abc import Callable
from pathlib import Path

import pytest

from repostyle.cli import main
from repostyle.rules import (
    RS_PACKAGE_MODULE_COUNT,
    Severity,
    check_package_module_count,
    severity_of,
)
from repostyle.runner import lint_package

_LIMITED = "[tool.repostyle]\npackage-module-limit = 3\n"


class TestCheckPackageModuleCount:
    @pytest.mark.parametrize(
        ("module_count", "expected_count"),
        [(29, 0), (30, 0), (31, 31)],
        ids=["under-limit", "at-limit", "over-limit"],
    )
    def test_DefaultLimit_ReportsEveryModuleOnlyOverThirty(
        self, tmp_path: Path, module_count: int, expected_count: int
    ) -> None:
        files = _write_modules(tmp_path, "src/wren", module_count)
        findings = list(check_package_module_count(files))
        assert len(findings) == expected_count
        assert {violation.rule for _, violation in findings} <= {
            RS_PACKAGE_MODULE_COUNT
        }

    def test_OverLimit_ReportsCountAndLimitAtFirstLine(self, tmp_path: Path) -> None:
        files = _write_modules(tmp_path, "src/wren", 4, _LIMITED)
        findings = list(check_package_module_count(files))
        assert sorted(path.name for path, _ in findings) == [
            "module_0.py",
            "module_1.py",
            "module_2.py",
            "module_3.py",
        ]
        _, violation = findings[0]
        assert (violation.line, violation.col) == (1, 1)
        assert violation.message == (
            "package 'src/wren' has 4 modules (limit 3); "
            + "group them into subpackages by concept"
        )

    @pytest.mark.parametrize(
        "extra",
        [
            ("__init__.py",),
            ("sub/module_a.py", "sub/module_b.py"),
            ("stub_pb2.py", "other_pb2.py"),
        ],
        ids=["init-module", "subpackage-modules", "excluded-modules"],
    )
    def test_ModulesOutsideDirectCount_AreNotCounted(
        self, tmp_path: Path, extra: tuple[str, ...]
    ) -> None:
        pyproject = _LIMITED + 'exclude = ["*_pb2.py"]\n'
        files = _write_modules(tmp_path, "src/wren", 3, pyproject)
        for name in extra:
            path = tmp_path / "src" / "wren" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            _ = path.write_text("", encoding="utf-8")
            files.append((path, ""))
        assert list(check_package_module_count(files)) == []

    def test_NamespaceDirectory_IsCounted(self, tmp_path: Path) -> None:
        files = _write_modules(tmp_path, "tests", 4, _LIMITED, has_init=False)
        findings = list(check_package_module_count(files))
        assert len(findings) == 4
        assert "package 'tests' has 4 modules" in findings[0][1].message

    @pytest.mark.parametrize(
        "value",
        ["0", "-1", '"30"', "true", "2.5"],
        ids=["zero", "negative", "string", "boolean", "float"],
    )
    def test_InvalidLimit_RaisesValueError(self, tmp_path: Path, value: str) -> None:
        pyproject = f"[tool.repostyle]\npackage-module-limit = {value}\n"
        files = _write_modules(tmp_path, "src/wren", 1, pyproject)
        with pytest.raises(ValueError, match="must be a positive integer"):
            _ = list(check_package_module_count(files))

    def test_SymlinkedModule_IsSkippedAndDoesNotBorrowItsTargetsConfig(
        self, tmp_path: Path
    ) -> None:
        a_files = _write_modules(tmp_path / "a", "pkg", 1, "")
        b_files = _write_modules(
            tmp_path / "b", "pkg", 2, "[tool.repostyle]\npackage-module-limit = 1\n"
        )
        link = tmp_path / "b" / "pkg" / "linked.py"
        link.symlink_to(a_files[0][0])
        findings = list(check_package_module_count([*b_files, (link, "")]))
        assert sorted(path.name for path, _ in findings) == [
            "module_0.py",
            "module_1.py",
        ]
        assert "has 2 modules (limit 1)" in findings[0][1].message

    def test_UndecodableModule_StillCounts(self, tmp_path: Path) -> None:
        files = _write_modules(tmp_path, "src/wren", 3, _LIMITED)
        undecodable = tmp_path / "src" / "wren" / "latin.py"
        _ = undecodable.write_bytes(b"NAME = '\xff'\n")
        findings = list(check_package_module_count(files))
        assert undecodable in {path for path, _ in findings}
        assert "has 4 modules (limit 3)" in findings[0][1].message

    def test_Severity_IsWarning(self) -> None:
        assert severity_of(RS_PACKAGE_MODULE_COUNT) is Severity.WARNING


class TestPackageModuleCountScope:
    def test_PackageRun_ReportsOnlyPassedPaths(self, tmp_path: Path) -> None:
        files = _write_modules(tmp_path, "src/wren", 4, _LIMITED)
        touched = files[0][0]
        findings = lint_package(
            [touched], {RS_PACKAGE_MODULE_COUNT}, root_paths=[tmp_path]
        )
        assert list(findings) == [touched.resolve()]

    def test_PackageRunOutsideWidePackage_ReportsNothing(self, tmp_path: Path) -> None:
        _ = _write_modules(tmp_path, "src/wren", 4, _LIMITED)
        quiet = _write_modules(tmp_path, "src/finch", 1, _LIMITED)
        findings = lint_package(
            [quiet[0][0]], {RS_PACKAGE_MODULE_COUNT}, root_paths=[tmp_path]
        )
        assert findings == {}

    @pytest.mark.parametrize(
        "order",
        [("a", "b"), ("b", "a")],
        ids=["quiet-project-first", "wide-project-first"],
    )
    def test_MixedProjectRun_ScansEachProjectFromItsOwnConfig(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        order: tuple[str, str],
    ) -> None:
        quiet = _write_modules(tmp_path / "a", "pkg", 1, "[tool.repostyle]\n")
        wide = _write_modules(
            tmp_path / "b", "pkg", 2, "[tool.repostyle]\npackage-module-limit = 1\n"
        )
        targets = {"a": quiet[0][0], "b": wide[1][0]}
        _ = main([str(targets[project]) for project in order])
        out = capsys.readouterr().out
        assert f"{targets['b']}:1:1: warning: RS085" in out
        assert out.count("RS085") == 1

    @pytest.mark.parametrize(
        ("target_name", "expected_count"),
        [("module_new.py", 1), ("module_0.py", 0)],
        ids=["added-module", "unchanged-module"],
    )
    def test_DiffRun_ReportsOnlyTheAddedEmptyModule(
        self,
        git_repo: Path,
        git: Callable[..., None],
        capsys: pytest.CaptureFixture[str],
        target_name: str,
        expected_count: int,
    ) -> None:
        pyproject = (
            '[tool.repostyle]\nselect = ["RS085"]\npackage-module-limit = 3\n'
            + "warnings-as-errors = true\n"
        )
        _ = _write_modules(git_repo, "src/wren", 3, pyproject)
        git("add", ".")
        git("commit", "-m", "base")
        package = git_repo / "src" / "wren"
        _ = (package / "module_new.py").write_text("", encoding="utf-8")
        git("add", ".")
        _ = main(["--diff", "--diff-base", "HEAD", str(package / target_name)])
        out = capsys.readouterr().out
        assert out.count(f"{target_name}:1:1: error: RS085") == expected_count
        assert out.count("RS085") == expected_count


def _write_modules(
    root: Path,
    directory: str,
    count: int,
    pyproject: str = "[tool.repostyle]\n",
    *,
    has_init: bool = True,
) -> list[tuple[Path, str]]:
    """Writes `count` modules into `root/directory` and returns them."""
    root.mkdir(parents=True, exist_ok=True)
    _ = (root / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    package = root / directory
    package.mkdir(parents=True, exist_ok=True)
    if has_init:
        _ = (package / "__init__.py").write_text("", encoding="utf-8")
    files: list[tuple[Path, str]] = []
    for index in range(count):
        path = package / f"module_{index}.py"
        source = f"VALUE = {index}\n"
        _ = path.write_text(source, encoding="utf-8")
        files.append((path, source))
    return files
