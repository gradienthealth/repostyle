import gc
import os
import tomllib
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, BinaryIO, cast

import pytest

from repostyle.cli import main
from repostyle.rules import (
    check_source_module_size,
    check_stdlib_type_checking_import,
)
from repostyle.runner import find_config_file, load_config

_ACRONYM_SOURCE = "\n\nif True:\n    class FhirClient: ...\n"
_HELPER_MODULE = (
    '__all__ = ["run"]\n\n\ndef helper():\n    return 1\n\n\n'
    + "def run():\n    return helper()\n"
)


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
        parses: list[BinaryIO] = []
        load = tomllib.load

        def counting_load(file: BinaryIO) -> dict[str, Any]:
            parses.append(file)
            return load(file)

        monkeypatch.setattr(tomllib, "load", counting_load)
        findings = [
            list(check_source_module_size(target, "x = 1\n")) for _ in range(500)
        ]
        assert findings == [[]] * 500
        assert len(parses) == 1

    def test_ConfigAndTargetVersionReads_ShareOneParse(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _ = (tmp_path / "pyproject.toml").write_text(
            '[project]\nrequires-python = ">=3.14"\n'
            + "[tool.repostyle]\nmax-source-file-lines = 400\n",
            encoding="utf-8",
        )
        target = tmp_path / "x.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        parses: list[object] = []
        load, loads = tomllib.load, tomllib.loads

        def counting_load(file: BinaryIO) -> dict[str, Any]:
            parses.append(file)
            return load(file)

        def counting_loads(text: str) -> dict[str, Any]:
            parses.append(text)
            return loads(text)

        monkeypatch.setattr(tomllib, "load", counting_load)
        monkeypatch.setattr(tomllib, "loads", counting_loads)
        assert list(check_source_module_size(target, "x = 1\n")) == []
        assert list(check_stdlib_type_checking_import(target, "x = 1\n")) == []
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


class TestFileStamps:
    def test_SameSizeRewriteKeepingMtime_IsReadAgain(self, tmp_path: Path) -> None:
        config = tmp_path / "pyproject.toml"
        _write_config(tmp_path, 'select = ["RS001"]\n')
        assert load_config(config) == {"select": ["RS001"]}
        before = config.stat()
        _write_config(tmp_path, 'select = ["RS002"]\n')
        os.utime(config, ns=(before.st_atime_ns, before.st_mtime_ns))
        assert config.stat().st_size == before.st_size
        assert load_config(config) == {"select": ["RS002"]}

    def test_AtomicReplaceKeepingMtime_IsReadAgain(self, tmp_path: Path) -> None:
        config = tmp_path / "pyproject.toml"
        _write_config(tmp_path, 'select = ["RS001"]\n')
        assert load_config(config) == {"select": ["RS001"]}
        before = config.stat()
        _write_config(tmp_path / "next", 'select = ["RS002"]\n')
        replacement = tmp_path / "next" / "pyproject.toml"
        os.utime(replacement, ns=(before.st_atime_ns, before.st_mtime_ns))
        _ = replacement.replace(config)
        assert load_config(config) == {"select": ["RS002"]}

    def test_PermissionRemoved_IsReadAgain(self, tmp_path: Path) -> None:
        config = tmp_path / "pyproject.toml"
        _write_config(tmp_path, 'select = ["RS001"]\n')
        assert load_config(config) == {"select": ["RS001"]}
        config.chmod(0)
        try:
            with pytest.raises(ValueError, match="Permission denied"):
                _ = load_config(config)
        finally:
            config.chmod(0o644)

    def test_DanglingConfigSymlink_IsFoundOnceItsTargetExists(
        self, tmp_path: Path
    ) -> None:
        project = tmp_path / "project"
        project.mkdir()
        target = project / "x.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        shared = tmp_path / "shared.toml"
        (project / "repostyle.toml").symlink_to(shared)
        before = find_config_file(target)
        _ = shared.write_text('select = ["RS001"]\n', encoding="utf-8")
        assert before != project / "repostyle.toml"
        assert find_config_file(target) == project / "repostyle.toml"

    def test_RepeatedEdits_KeepOneCachedValuePerFile(self, tmp_path: Path) -> None:
        """Each edit replaces the cached settings instead of adding to them."""
        config = tmp_path / "pyproject.toml"
        tracemalloc.start()
        try:
            for edit in range(40):
                names = ", ".join(f'"name{edit}x{index}"' for index in range(5000))
                _write_config(tmp_path, f"public-names = [{names}]\n")
                _ = load_config(config)
            _ = gc.collect()
            held, _ = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert held < 5_000_000

    def test_LoadedConfig_IsTheCallersOwnCopy(self, tmp_path: Path) -> None:
        config = tmp_path / "pyproject.toml"
        _write_config(tmp_path, 'select = ["RS001"]\n')
        loaded = load_config(config)
        assert loaded is not None
        cast("list[str]", loaded["select"]).append("RS002")
        assert load_config(config) == {"select": ["RS001"]}

    def test_KeywordCallIntoACachedRead_KeepsItsSettings(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """`public-names`, read by a keyword call, keeps `helper` public."""
        _write_config(tmp_path, 'select = ["RS029"]\npublic-names = ["helper"]\n')
        target = tmp_path / "app.py"
        _ = target.write_text(_HELPER_MODULE, encoding="utf-8")
        assert _lint(capsys, target) == (0, "")


def _lint(capsys: pytest.CaptureFixture[str], *paths: Path) -> tuple[int, str]:
    """Runs one lint over `paths` and returns its exit code and stdout."""
    exit_code = main(["--no-explain-hint", *(str(path) for path in paths)])
    return exit_code, capsys.readouterr().out


def _write_config(directory: Path, settings: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    _ = (directory / "pyproject.toml").write_text(
        f"[tool.repostyle]\n{settings}", encoding="utf-8"
    )
