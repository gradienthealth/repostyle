from collections.abc import Callable
from pathlib import Path

import pytest

_ModuleFile = tuple[Path, str]
_ModuleMap = dict[str, str]


@pytest.fixture
def write_package(tmp_path: Path) -> Callable[[_ModuleMap], list[_ModuleFile]]:
    """Returns a writer creating a minimal `src/pkg` package."""

    def write(modules: _ModuleMap) -> list[_ModuleFile]:
        _ = (tmp_path / "pyproject.toml").write_text(
            "[tool.repostyle]\n", encoding="utf-8"
        )
        package = tmp_path / "src" / "pkg"
        package.mkdir(parents=True, exist_ok=True)
        _ = (package / "__init__.py").write_text("", encoding="utf-8")
        files: list[tuple[Path, str]] = []
        for name, source in modules.items():
            path = package / name
            _ = path.write_text(source, encoding="utf-8")
            files.append((path, source))
        return files

    return write


@pytest.fixture
def write_tree(tmp_path: Path) -> Callable[..., list[_ModuleFile]]:
    """Returns a writer placing modules under `tmp_path/src` as packages."""

    def write(modules: dict[str, str], pyproject: str = "") -> list[_ModuleFile]:
        _ = (tmp_path / "pyproject.toml").write_text(pyproject, encoding="utf-8")
        src = tmp_path / "src"
        files: list[_ModuleFile] = []
        for name, source in modules.items():
            path = src / name
            path.parent.mkdir(parents=True, exist_ok=True)
            for parent in path.parents:
                if parent == src:
                    break
                (parent / "__init__.py").touch()
            _ = path.write_text(source, encoding="utf-8")
            files.append((path, source))
        return files

    return write
