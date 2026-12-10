from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from repostyle.cli import main
from repostyle.rules import (
    RS_PACKAGE_MODULE_COUNT,
    Severity,
    check_package_module_count,
    severity_of,
)
from repostyle.runner import lint_path

_LIMITED = "[tool.repostyle]\npackage-module-limit = 3\n"


class TestCheckPackageModuleCount:
    @pytest.mark.parametrize(
        ("module_count", "expected_count"),
        [(29, 0), (30, 0), (31, 1)],
        ids=["under-limit", "at-limit", "over-limit"],
    )
    def test_DefaultLimit_WarnsOnlyOverThirty(
        self, tmp_path: Path, module_count: int, expected_count: int
    ) -> None:
        modules = _write_modules(tmp_path, "src/wren", module_count)
        violations = list(check_package_module_count(modules[0]))
        assert len(violations) == expected_count
        assert {violation.rule for violation in violations} <= {RS_PACKAGE_MODULE_COUNT}

    def test_OverLimit_ReportsCountAndLimitAtFirstLine(self, tmp_path: Path) -> None:
        modules = _write_modules(tmp_path, "src/wren", 4, _LIMITED)
        violations = list(check_package_module_count(modules[2]))
        assert [(v.line, v.col) for v in violations] == [(1, 1)]
        assert violations[0].message == (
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
        modules = _write_modules(tmp_path, "src/wren", 3, pyproject)
        for name in extra:
            path = tmp_path / "src" / "wren" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            _ = path.write_text("", encoding="utf-8")
        assert list(check_package_module_count(modules[0])) == []

    def test_InitModule_IsNotReported(self, tmp_path: Path) -> None:
        _ = _write_modules(tmp_path, "src/wren", 4, _LIMITED)
        init = tmp_path / "src" / "wren" / "__init__.py"
        assert list(check_package_module_count(init)) == []

    def test_NamespaceDirectory_IsCounted(self, tmp_path: Path) -> None:
        modules = _write_modules(tmp_path, "tests", 4, _LIMITED, has_init=False)
        violations = list(check_package_module_count(modules[0]))
        assert "package 'tests' has 4 modules" in violations[0].message

    @pytest.mark.parametrize(
        "value",
        ["0", "-1", '"30"', "true", "2.5"],
        ids=["zero", "negative", "string", "boolean", "float"],
    )
    def test_InvalidLimit_RaisesValueError(self, tmp_path: Path, value: str) -> None:
        pyproject = f"[tool.repostyle]\npackage-module-limit = {value}\n"
        modules = _write_modules(tmp_path, "src/wren", 1, pyproject)
        with pytest.raises(ValueError, match="expected a positive integer"):
            _ = list(check_package_module_count(modules[0]))

    def test_SymlinkedModule_IsSkippedAndNotCounted(self, tmp_path: Path) -> None:
        target = _write_modules(tmp_path / "a", "pkg", 1, "")[0]
        modules = _write_modules(
            tmp_path / "b", "pkg", 2, "[tool.repostyle]\npackage-module-limit = 1\n"
        )
        link = tmp_path / "b" / "pkg" / "linked.py"
        link.symlink_to(target)
        assert list(check_package_module_count(link)) == []
        violations = list(check_package_module_count(modules[0]))
        assert "has 2 modules (limit 1)" in violations[0].message

    def test_UndecodableSiblingsOfADecodableModule_StillCount(
        self, tmp_path: Path
    ) -> None:
        checked = _write_modules(tmp_path, "src/wren", 1, _LIMITED)[0]
        latin = [tmp_path / "src" / "wren" / f"latin_{index}.py" for index in range(3)]
        for path in latin:
            _ = path.write_bytes(b"NAME = '\xff'\n")
        violations = list(check_package_module_count(checked))
        assert "has 4 modules (limit 3)" in violations[0].message
        assert lint_path(latin[0], {RS_PACKAGE_MODULE_COUNT}) == []

    def test_UnlistableDirectory_ReportsNothing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        modules = _write_modules(tmp_path, "src/wren", 4, _LIMITED)

        def refuse(_self: Path) -> Iterator[Path]:
            raise PermissionError

        monkeypatch.setattr(Path, "iterdir", refuse)
        assert list(check_package_module_count(modules[0])) == []

    def test_Severity_IsWarning(self) -> None:
        assert severity_of(RS_PACKAGE_MODULE_COUNT) is Severity.WARNING


class TestPackageModuleCountScope:
    def test_ChangedFilesRun_ReportsOnlyPassedPaths(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        pyproject = _LIMITED + 'select = ["RS085"]\n'
        modules = _write_modules(tmp_path, "src/wren", 4, pyproject)
        _ = main([str(modules[0])])
        out = capsys.readouterr().out
        assert out.count("RS085") == 1
        assert f"{modules[0]}:1:1: warning: RS085" in out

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
) -> list[Path]:
    """Writes `count` modules into `root/directory` and returns their paths."""
    root.mkdir(parents=True, exist_ok=True)
    _ = (root / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    package = root / directory
    package.mkdir(parents=True, exist_ok=True)
    if has_init:
        _ = (package / "__init__.py").write_text("", encoding="utf-8")
    modules: list[Path] = []
    for index in range(count):
        path = package / f"module_{index}.py"
        _ = path.write_text(f"VALUE = {index}\n", encoding="utf-8")
        modules.append(path)
    return modules
