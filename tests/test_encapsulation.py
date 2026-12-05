from pathlib import Path

import pytest

from repostyle.rules import RS_PRIVATE_IMPORT, check_private_import


class TestCheckPrivateImport:
    @pytest.mark.parametrize(
        "source",
        [
            "from myapp.core import run\n",
            "from myapp.core.engine import run\n",
            "from numpy.core import _multiarray\n",
            "from ._engine import run\n",
            "from myapp.core import __version__\n",
        ],
        ids=[
            "public_surface",
            "public_submodule",
            "third_party_internal",
            "relative_import",
            "dunder_name",
        ],
    )
    def test_PublicOrForeignImport_NoViolation(
        self, tmp_path: Path, source: str
    ) -> None:
        target = _write(tmp_path, "src/myapp/api/views.py", source)
        assert list(check_private_import(target, source)) == []

    def test_ImportFromWithinOwningPackage_NoViolation(self, tmp_path: Path) -> None:
        source = "from myapp.core._engine import run\n"
        target = _write(tmp_path, "src/myapp/core/service.py", source)
        assert list(check_private_import(target, source)) == []

    def test_PackageInitReexportsOwnInternal_NoViolation(self, tmp_path: Path) -> None:
        source = "from myapp.core._engine import run\n"
        target = _write(tmp_path, "src/myapp/core/__init__.py", source)
        assert list(check_private_import(target, source)) == []

    def test_TestModuleReachingInternal_NoViolation(self, tmp_path: Path) -> None:
        source = "from myapp.core._engine import run\n"
        target = _write(tmp_path, "tests/test_service.py", source)
        assert list(check_private_import(target, source)) == []

    def test_FileOutsideAnyPackage_NoViolation(self, tmp_path: Path) -> None:
        source = "from myapp.core._engine import run\n"
        target = tmp_path / "script.py"
        target.write_text(source, encoding="utf-8")
        assert list(check_private_import(target, source)) == []

    @pytest.mark.parametrize(
        "source",
        [
            "from myapp.core._engine import run\n",
            "import myapp.core._engine\n",
            "from myapp.core.engine import _run\n",
            "from myapp.core.engine import run, _run\n",
            "from myapp.rules._shared import parse\n",
        ],
        ids=[
            "private_module_from",
            "private_module_import",
            "private_name_from_public_module",
            "mixed_names_only_private_flags",
            "sibling_package_internal",
        ],
    )
    def test_ReachIntoAnotherPackageInternal_FlagsViolation(
        self, tmp_path: Path, source: str
    ) -> None:
        target = _write(tmp_path, "src/myapp/api/views.py", source)
        violations = list(check_private_import(target, source))
        assert len(violations) == 1
        assert violations[0].rule == RS_PRIVATE_IMPORT
        assert violations[0].line == 1


class TestCheckPrivateImportInOptedInTests:
    @pytest.mark.parametrize(
        ("package", "source"),
        [
            ("src/myapp/core/engine.py", "from myapp.core._engine import run\n"),
            ("src/myapp/core/engine.py", "from myapp.core.engine import _QUERY\n"),
            ("myapp/core/engine.py", "import myapp.core._engine\n"),
            ("helpers.py", "from helpers import _build\n"),
        ],
        ids=[
            "src_layout_private_module",
            "private_name",
            "flat_layout",
            "top_level_module",
        ],
    )
    def test_OptedInTestReachingInternal_FlagsViolation(
        self, tmp_path: Path, package: str, source: str
    ) -> None:
        _write_config(tmp_path, '["tests/*"]')
        _write(tmp_path, package, "")
        target = _write(tmp_path, "tests/unit/test_service.py", source)
        violations = list(check_private_import(target, source))
        assert len(violations) == 1
        assert violations[0].rule == RS_PRIVATE_IMPORT
        assert violations[0].line == 1

    @pytest.mark.parametrize(
        ("globs", "source"),
        [
            ('["tests/unit/*"]', "from myapp.core._engine import run\n"),
            ('["tests/*"]', "from numpy.core import _multiarray\n"),
            ('["tests/*"]', "from myapp.core import run\n"),
        ],
        ids=["glob_misses_file", "third_party_internal", "public_surface"],
    )
    def test_OptedInTestOutsideScope_NoViolation(
        self, tmp_path: Path, globs: str, source: str
    ) -> None:
        _write_config(tmp_path, globs)
        _write(tmp_path, "src/myapp/core/engine.py", "")
        target = _write(tmp_path, "tests/integration/test_service.py", source)
        assert list(check_private_import(target, source)) == []

    def test_OptedInTestImportingPackageAboveConfig_NoViolation(
        self, tmp_path: Path
    ) -> None:
        _write(tmp_path, "myapp/core/engine.py", "")
        service = tmp_path / "services" / "foo"
        _write_config(service, '["tests/*"]')
        source = "from myapp.core._engine import run\n"
        target = _write(service, "tests/test_service.py", source)
        assert list(check_private_import(target, source)) == []

    def test_OptedInTestImportingOwnPackageSupport_NoViolation(
        self, tmp_path: Path
    ) -> None:
        _write_config(tmp_path, '["tests/*"]')
        (tmp_path / "tests").mkdir()
        (tmp_path / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (tmp_path / "tests" / "_support.py").write_text("", encoding="utf-8")
        source = "from tests._support import build\n"
        target = _write(tmp_path, "tests/test_service.py", source)
        assert list(check_private_import(target, source)) == []


def _write(tmp_path: Path, relative: str, source: str) -> Path:
    """Writes `source` at `relative`, seeding `__init__.py` up its packages.

    Every directory from `myapp` down to the file becomes a package so the rule
    can resolve the file's dotted module name.
    """
    target = tmp_path / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    parts = Path(relative).parts
    if "myapp" in parts:
        root = parts.index("myapp")
        package = tmp_path.joinpath(*parts[:root])
        for part in parts[root:-1]:
            package = package / part
            (package / "__init__.py").touch()
    target.write_text(source, encoding="utf-8")
    return target


def _write_config(tmp_path: Path, globs: str) -> None:
    """Writes a `pyproject.toml` opting the given test globs into RS048."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "pyproject.toml").write_text(
        f"[tool.repostyle]\nprivate-import-test-globs = {globs}\n", encoding="utf-8"
    )
