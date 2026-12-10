import symtable
from pathlib import Path

import pytest

from repostyle.rules import (
    ALL_RULE_IDS,
    RS_SHOULD_BE_PRIVATE,
)
from repostyle.runner import (
    expand_paths,
    lint_package,
)

_HELPER_MODULE = (
    '__all__ = ["run"]\n\n\ndef helper():\n    return 1\n\n\n'
    + "def run():\n    return helper()\n"
)

_UNDERWRAPPED_DOCSTRING = 'def f():\n    """Summary.\n\n    aaa\n    bbb\n    """\n'

_ACRONYM_AND_SUFFIX_SOURCE = "class FhirManager: ...\n"


class TestExpandPaths:
    def test_Directory_ExpandsToLintableFilesSorted(self, tmp_path: Path) -> None:
        _ = (tmp_path / "b.py").write_text("x = 1\n", encoding="utf-8")
        _ = (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
        _ = (tmp_path / "notes.txt").write_text("x\n", encoding="utf-8")
        assert expand_paths([tmp_path]) == [tmp_path / "a.py", tmp_path / "b.py"]

    def test_Directory_RecursesIntoSubdirectories(self, tmp_path: Path) -> None:
        nested = tmp_path / "pkg"
        nested.mkdir()
        target = nested / "x.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        assert expand_paths([tmp_path]) == [target]

    def test_Directory_SkipsCacheAndBuildDirectories(self, tmp_path: Path) -> None:
        for skipped in (".git", ".venv", ".mypy_cache", "build", "__pycache__"):
            hidden = tmp_path / skipped
            hidden.mkdir()
            _ = (hidden / "x.py").write_text("x = 1\n", encoding="utf-8")
        assert expand_paths([tmp_path]) == []

    @pytest.mark.parametrize(
        "directory", [".github/workflows", ".claude"], ids=["github", "claude"]
    )
    def test_UnprunedDotDirectory_IsWalked(
        self, tmp_path: Path, directory: str
    ) -> None:
        nested = tmp_path / directory
        nested.mkdir(parents=True)
        target = nested / "x.yaml"
        _ = target.write_text("k: v\n", encoding="utf-8")
        assert expand_paths([tmp_path]) == [target]

    def test_DotPrefixedFile_IsWalked(self, tmp_path: Path) -> None:
        config = tmp_path / ".pre-commit-config.yaml"
        _ = config.write_text("k: v\n", encoding="utf-8")
        app = tmp_path / "app.py"
        _ = app.write_text("x = 1\n", encoding="utf-8")
        assert expand_paths([tmp_path]) == [config, app]

    def test_File_PassesThroughRegardlessOfSuffix(self, tmp_path: Path) -> None:
        target = tmp_path / "notes.txt"
        _ = target.write_text("x\n", encoding="utf-8")
        assert expand_paths([target]) == [target]

    @pytest.mark.parametrize(
        "second_arg", ["file", "nested_dir"], ids=["file", "nested_dir"]
    )
    def test_OverlappingArgument_DropsTheDuplicate(
        self, tmp_path: Path, second_arg: str
    ) -> None:
        nested = tmp_path / "pkg"
        nested.mkdir()
        target = nested / "x.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        second = target if second_arg == "file" else nested
        assert expand_paths([tmp_path, second]) == [target]

    def test_SymlinkSortedFirst_KeepsTheRealFile(self, tmp_path: Path) -> None:
        target = tmp_path / "m0.py"
        _ = target.write_text("x = 1\n", encoding="utf-8")
        (tmp_path / "alias.py").symlink_to(target.name)
        assert expand_paths([tmp_path]) == [target]

    def test_SymlinkWithAnotherSuffix_KeepsTheSymlinkSpelling(
        self, tmp_path: Path
    ) -> None:
        target = tmp_path / "setup"
        _ = target.write_text("#!/bin/sh\n", encoding="utf-8")
        link = tmp_path / "setup.sh"
        link.symlink_to(target.name)
        assert expand_paths([link, target]) == [link]

    @pytest.mark.parametrize(
        ("globs", "dropped", "kept"),
        [
            ('["*_grpc/*.py"]', ["pkg/_grpc/stub.py"], ["pkg/app.py"]),
            (
                '["vendor/*", "*_pb2.py"]',
                ["vendor/lib.py", "service_pb2.py"],
                ["app.py"],
            ),
        ],
        ids=["single_glob", "multiple_globs"],
    )
    def test_ExcludeGlobs_DropsMatchingFiles(
        self, tmp_path: Path, globs: str, dropped: list[str], kept: list[str]
    ) -> None:
        _write_exclude_config(tmp_path, globs)
        for relative in [*dropped, *kept]:
            target = tmp_path / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            _ = target.write_text("x = 1\n", encoding="utf-8")
        expanded = expand_paths([tmp_path])
        assert {tmp_path / relative for relative in dropped}.isdisjoint(expanded)
        assert {tmp_path / relative for relative in kept} <= set(expanded)

    def test_ExcludedFilePassedExplicitly_DropsFromScan(self, tmp_path: Path) -> None:
        _write_exclude_config(tmp_path, '["_grpc/*.py"]')
        generated = tmp_path / "_grpc"
        generated.mkdir()
        stub = generated / "stub.py"
        _ = stub.write_text("x = 1\n", encoding="utf-8")
        assert expand_paths([stub]) == []


class TestLintPackage:
    def test_EveryPackageRule_ParsesEachFileOnce(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Every package rule reads every file, so each must share one parse.

        The package outnumbers any small cache bound, and each source names
        `tmp_path` so no earlier test has parsed it. A parse resolves the
        source's scopes, so counting the scope tables built for `<source>`
        counts parses.
        """
        paths = [tmp_path / f"mod_{number}.py" for number in range(300)]
        for path in paths:
            _ = path.write_text(f"# {path}\n{_HELPER_MODULE}", encoding="utf-8")
        parsed: list[str] = []
        build_table = symtable.symtable

        def counting_symtable(
            code: str, filename: str, compile_type: str
        ) -> symtable.SymbolTable:
            if filename == "<source>":
                parsed.append(code)
            return build_table(code, filename, compile_type)

        monkeypatch.setattr(symtable, "symtable", counting_symtable)
        _ = lint_package(paths, ALL_RULE_IDS, root_paths=[tmp_path])
        assert len(parsed) == len(paths)

    def test_RootPathsOverride_ScansTheOriginalArgumentsTree(
        self, tmp_path: Path
    ) -> None:
        """Passing `root_paths` widens the scan to the real package root.

        Without it the scan misses the call to `helper` in `outer.py` and
        misreports it as should-be-private; with it the finding disappears.
        """
        nested = tmp_path / "aaa_sub"
        nested.mkdir()
        target = nested / "mod.py"
        _ = target.write_text(
            '__all__ = ["run"]\n\n\ndef helper():\n    return 1\n\n\n'
            + "def run():\n    return helper()\n",
            encoding="utf-8",
        )
        _ = (tmp_path / "outer.py").write_text(
            "def go():\n    return helper()\n", encoding="utf-8"
        )
        expanded = [target]
        narrow = lint_package(expanded, {RS_SHOULD_BE_PRIVATE})
        broad = lint_package(expanded, {RS_SHOULD_BE_PRIVATE}, root_paths=[tmp_path])
        assert target.resolve() in narrow
        assert broad == {}

    def test_ExcludedFileReference_KeepsNamePublic(self, tmp_path: Path) -> None:
        """A reference from an excluded file keeps a name off RS029.

        `helper` is used only from an `exclude`-silenced `_grpc` stub, so
        dropping that stub from the cross-module index would misreport it as
        should-be-private. The index reads the excluded file, so the reference
        counts and the name is left public.
        """
        _write_exclude_config(tmp_path, '["_grpc/*.py"]')
        assert not _is_helper_flagged(tmp_path, "_grpc/stub.py")


class TestPackageWalkPruning:
    def test_VenvDirectory_PrunedFromPackageIndex(self, tmp_path: Path) -> None:
        """A working-tree `venv/` is pruned by the structural skip alone.

        Reading and tokenizing every file under a working-tree virtualenv was
        what made a run go CPU-bound for minutes in a venv-heavy repo, so a
        `venv` subtree must never be descended.
        """
        _ = (tmp_path / "pyproject.toml").write_text(
            "[tool.repostyle]\n", encoding="utf-8"
        )
        assert _is_helper_flagged(tmp_path, "venv/lib/dep.py")


class TestNestedCheckoutPruning:
    """A directory holding its own `.git` is another repo, so it is pruned.

    A `git worktree` parked under `.claude/` is a whole second copy of the
    repo. Reading it dominates the package scan, and it silences RS029: the
    copy of a module counts as a second module referencing every name the
    original defines. A subproject with no `.git` of its own is part of this
    repo and stays in the index.
    """

    def test_ClonedRepository_PrunedFromPackageIndex(self, tmp_path: Path) -> None:
        """A clone's `.git` directory marks the tree as a separate checkout."""
        _ = (tmp_path / "pyproject.toml").write_text(
            "[tool.repostyle]\n", encoding="utf-8"
        )
        (tmp_path / "vendor" / "dep" / ".git").mkdir(parents=True)
        assert _is_helper_flagged(tmp_path, "vendor/dep/dep.py")

    def test_NestedCheckout_DroppedFromDirectoryExpansion(self, tmp_path: Path) -> None:
        """The same prune applies when a directory argument is expanded."""
        worktree = tmp_path / "wt"
        worktree.mkdir()
        _ = (worktree / ".git").write_text("gitdir: /elsewhere\n", encoding="utf-8")
        _ = (worktree / "copy.py").write_text("x = 1\n", encoding="utf-8")
        target = tmp_path / "app.py"
        _ = target.write_text("y = 2\n", encoding="utf-8")
        assert expand_paths([tmp_path]) == [target]

    def test_SubprojectWithoutGit_StaysInPackageIndex(self, tmp_path: Path) -> None:
        """A monorepo subproject is part of this repo, so it is still read.

        Its own `pyproject.toml` does not make it a separate checkout, and
        pruning on that file instead would drop a real cross-module reference.
        """
        _ = (tmp_path / "pyproject.toml").write_text(
            "[tool.repostyle]\n", encoding="utf-8"
        )
        subproject = tmp_path / "packages" / "sub"
        subproject.mkdir(parents=True)
        _ = (subproject / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        assert not _is_helper_flagged(tmp_path, "packages/sub/mod.py")

    def test_WalkRoot_NeverPrunedByItsOwnGit(self, tmp_path: Path) -> None:
        """A run from inside a checkout walks it, since only children prune."""
        _ = (tmp_path / ".git").write_text("gitdir: /elsewhere\n", encoding="utf-8")
        _ = (tmp_path / "pyproject.toml").write_text(
            "[tool.repostyle]\n", encoding="utf-8"
        )
        assert _is_helper_flagged(tmp_path)

    def test_WorktreeCopyOfAModule_NoLongerMasksTheFinding(
        self, tmp_path: Path
    ) -> None:
        """A stale worktree copy stops counting as a cross-module reference.

        `helper` is used only inside `app.py`, so RS029 fires. A byte-identical
        copy under a worktree would otherwise register as another module using
        the name and silence the rule.
        """
        _ = (tmp_path / "pyproject.toml").write_text(
            "[tool.repostyle]\n", encoding="utf-8"
        )
        source = (
            '__all__ = ["run"]\n\n\ndef helper():\n    return 1\n\n\n'
            + "def run():\n    return helper()\n"
        )
        target = tmp_path / "app.py"
        _ = target.write_text(source, encoding="utf-8")
        worktree = tmp_path / ".claude" / "worktrees" / "wt"
        worktree.mkdir(parents=True)
        _ = (worktree / ".git").write_text("gitdir: /elsewhere\n", encoding="utf-8")
        _ = (worktree / "app.py").write_text(source, encoding="utf-8")
        findings = lint_package([target], {RS_SHOULD_BE_PRIVATE}, root_paths=[tmp_path])
        assert [v.line for v in findings[target.resolve()]] == [4]


class TestGitignorePatterns:
    """Which directories a `.gitignore` prunes from the walk when respected."""

    @pytest.mark.parametrize(
        ("gitignore", "pruned", "kept"),
        [
            (
                "/out\ngen/\nsrc/generated\n",
                ["out/x.py", "gen/x.py", "src/gen/x.py", "src/generated/x.py"],
                ["sub/out/x.py", "src/x.py"],
            ),
            ("# a comment\n\n   \ngen/\n", ["gen/x.py"], ["src/x.py"]),
            ("out/\n!out/keep\ngen/\n", ["gen/x.py"], ["out/x.py", "out/keep/x.py"]),
            ("out/\n!keep\n", [], ["out/x.py"]),
            ("", [], ["out/x.py"]),
        ],
        ids=[
            "anchored_and_bare",
            "comments_and_blanks",
            "negated_subtree_spares_parent",
            "unanchored_negation_disables",
            "empty",
        ],
    )
    def test_GitignoreLine_PrunesMatchingDirectories(
        self, tmp_path: Path, gitignore: str, pruned: list[str], kept: list[str]
    ) -> None:
        _write_gitignore_repo(tmp_path, should_respect=True, gitignore=gitignore)
        for relative in [*pruned, *kept]:
            target = tmp_path / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            _ = target.write_text("x = 1\n", encoding="utf-8")
        expanded = expand_paths([tmp_path])
        assert {tmp_path / relative for relative in pruned}.isdisjoint(expanded)
        assert {tmp_path / relative for relative in kept} <= set(expanded)


class TestWalkGitignorePruning:
    """Honoring `.gitignore` prunes a tree from every walk when opted in.

    A gitignored path is treated as outside the repo entirely, so it is pruned
    from both the findings walk and the whole-package index, unlike `exclude`,
    which keeps a file readable by the cross-module index. The flag is off by
    default, so a repo that has not opted in walks a gitignored tree unchanged.
    """

    def test_RespectGitignore_PrunesTreeFromExpansion(self, tmp_path: Path) -> None:
        _write_gitignore_repo(tmp_path, should_respect=True, gitignore="vendored/\n")
        (tmp_path / "vendored").mkdir()
        _ = (tmp_path / "vendored" / "dep.py").write_text("x = 1\n", encoding="utf-8")
        _ = (tmp_path / "app.py").write_text("y = 2\n", encoding="utf-8")
        expanded = expand_paths([tmp_path])
        assert tmp_path / "vendored" / "dep.py" not in expanded
        assert tmp_path / "app.py" in expanded

    def test_FlagOff_WalksGitignoredTree(self, tmp_path: Path) -> None:
        _write_gitignore_repo(tmp_path, should_respect=False, gitignore="vendored/\n")
        (tmp_path / "vendored").mkdir()
        _ = (tmp_path / "vendored" / "dep.py").write_text("x = 1\n", encoding="utf-8")
        _ = (tmp_path / "app.py").write_text("y = 2\n", encoding="utf-8")
        assert tmp_path / "vendored" / "dep.py" in expand_paths([tmp_path])

    def test_GitignoredFileReference_DropsNameFromIndex(self, tmp_path: Path) -> None:
        """A reference from a gitignored file no longer keeps a name public.

        Unlike `exclude`, `respect-gitignore` makes the referencing `_grpc`
        stub invisible to the cross-module index, so `helper` reads as used
        only within its own module and RS029 flags it should-be-private. This
        is the clean split from the exclude case, which keeps `helper` public.
        """
        _write_gitignore_repo(tmp_path, should_respect=True, gitignore="_grpc/\n")
        assert _is_helper_flagged(tmp_path, "_grpc/stub.py")


def _is_helper_flagged(tmp_path: Path, *callers: str) -> bool:
    """Reports whether RS029 flags the `helper` an `app.py` defines.

    `helper` is used inside `app.py` and called from each file in `callers`, so
    a finding means the package index read none of those callers.
    """
    target = tmp_path / "app.py"
    _ = target.write_text(_HELPER_MODULE, encoding="utf-8")
    for caller in callers:
        path = tmp_path / caller
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text("def go():\n    return helper()\n", encoding="utf-8")
    findings = lint_package([target], {RS_SHOULD_BE_PRIVATE}, root_paths=[tmp_path])
    return target.resolve() in findings


def _write_exclude_config(tmp_path: Path, exclude: str) -> None:
    _ = (tmp_path / "pyproject.toml").write_text(
        f"[tool.repostyle]\nexclude = {exclude}\n", encoding="utf-8"
    )


def _write_gitignore_repo(
    tmp_path: Path, *, should_respect: bool, gitignore: str
) -> None:
    flag = "\nrespect-gitignore = true" if should_respect else ""
    _ = (tmp_path / "pyproject.toml").write_text(
        f"[tool.repostyle]{flag}\n", encoding="utf-8"
    )
    _ = (tmp_path / ".gitignore").write_text(gitignore, encoding="utf-8")


class TestPackageFilesByteOrderMark:
    def test_UseInFileWithByteOrderMark_CountsAcrossModules(
        self, tmp_path: Path
    ) -> None:
        _ = (tmp_path / "pyproject.toml").write_text(
            "[tool.repostyle]\n", encoding="utf-8"
        )
        library = tmp_path / "lib.py"
        _ = library.write_text(
            "def helper():\n    return 1\n\n\ndef run():\n    return helper()\n",
            encoding="utf-8",
        )
        _ = (tmp_path / "app.py").write_text(
            "﻿from lib import helper\n\nVALUE = helper()\n", encoding="utf-8"
        )
        findings = lint_package(
            [library], {RS_SHOULD_BE_PRIVATE}, root_paths=[tmp_path]
        )
        assert findings == {}
