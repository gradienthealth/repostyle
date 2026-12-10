import subprocess
from collections.abc import Callable
from pathlib import Path

from repostyle.changed_lines import DiffScope, resolve_diff_base


class TestChangedLines:
    def test_ModifiedLine_ReportsThatLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        target = git_repo / "m.py"
        _ = target.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
        git("add", "m.py")
        git("commit", "-m", "base")
        _ = target.write_text("a = 1\nb = 22\nc = 3\n", encoding="utf-8")
        assert DiffScope("HEAD").changed_lines(target) == frozenset({2})

    def test_AddedLines_ReportsEachNewLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        target = _commit_file(git_repo, git, "m.py", "a = 1\n")
        _ = target.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
        assert DiffScope("HEAD").changed_lines(target) == frozenset({2, 3})

    def test_AddedEmptyFile_ReportsLineOne(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "tracked.py", "a = 1\n")
        added = git_repo / "new.py"
        _ = added.write_text("", encoding="utf-8")
        git("add", "new.py")
        assert DiffScope("HEAD").changed_lines(added) == frozenset({1})

    def test_PureRename_ReportsNoLines(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        (git_repo / "pkg").mkdir()
        git("mv", "old.py", "pkg/new.py")
        assert (
            DiffScope("HEAD").changed_lines(git_repo / "pkg" / "new.py") == frozenset()
        )

    def test_EditedRename_ReportsOnlyTheEditedLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        git("mv", "old.py", "new.py")
        renamed = git_repo / "new.py"
        _ = renamed.write_text("a = 1\nb = 22\nc = 3\n", encoding="utf-8")
        assert DiffScope("HEAD").changed_lines(renamed) == frozenset({2})

    def test_PureCopy_ReportsNoLines(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        copy = git_repo / "copy.py"
        _ = copy.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
        git("add", "copy.py")
        assert DiffScope("HEAD").changed_lines(copy) == frozenset()

    def test_NewFileResemblingExisting_ReportsEveryLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        source = "import os\nimport sys\n\n\ndef main():\n    return 1\n"
        _ = _commit_file(git_repo, git, "a.py", source)
        added = git_repo / "b.py"
        _ = added.write_text(source.replace("main", "helper"), encoding="utf-8")
        git("add", "b.py")
        assert DiffScope("HEAD").changed_lines(added) == frozenset(range(1, 7))

    def test_AddedFileBesideRename_ReportsEveryLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        git("mv", "old.py", "moved.py")
        added = git_repo / "new.py"
        _ = added.write_text("x = 1\ny = 2\n", encoding="utf-8")
        git("add", "new.py")
        assert DiffScope("HEAD").changed_lines(added) == frozenset({1, 2})

    def test_AddedLineStartingWithPlusSigns_ReportsThatLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        target = _commit_file(git_repo, git, "m.txt", "a\n")
        _ = target.write_text("a\n++b\n", encoding="utf-8")
        assert DiffScope("HEAD").changed_lines(target) == frozenset({2})

    def test_EditedLatin1RenameBesideNewFile_ReportsTheNewFile(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = (git_repo / "old.txt").write_bytes("caf\xe9 1\nb\nc\n".encode("latin-1"))
        git("add", "old.txt")
        git("commit", "-m", "base")
        git("mv", "old.txt", "new.txt")
        _ = (git_repo / "new.txt").write_bytes("caf\xe9 1\nB\nc\n".encode("latin-1"))
        added = git_repo / "added.py"
        _ = added.write_text("a = 1\nb = 2\n", encoding="utf-8")
        git("add", ".")
        scope = DiffScope("HEAD")
        assert scope.changed_lines(added) == frozenset({1, 2})
        assert scope.changed_lines(git_repo / "new.txt") == frozenset({2})

    def test_RenameToQuotedName_ReportsNoLines(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        git("mv", "old.py", 'odd"\\\tname.py')
        renamed = git_repo / 'odd"\\\tname.py'
        assert DiffScope("HEAD").changed_lines(renamed) == frozenset()

    def test_CrossDirectoryRenameWithRelativeDiffs_ReportsNoLines(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        git("config", "diff.relative", "true")
        (git_repo / "pkg").mkdir()
        git("mv", "old.py", "pkg/new.py")
        assert DiffScope("HEAD").changed_lines(git_repo / "pkg" / "new.py") == (
            frozenset()
        )

    def test_PureRenameOfEmptyFile_ReportsNoLines(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "")
        git("mv", "old.py", "new.py")
        assert DiffScope("HEAD").changed_lines(git_repo / "new.py") == frozenset()

    def test_PureRenameOfBinaryFile_ReportsNoLines(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = (git_repo / ".gitattributes").write_text("*.dat binary\n", encoding="utf-8")
        _ = _commit_file(git_repo, git, "old.dat", "a\nb\n")
        git("mv", "old.dat", "new.dat")
        assert DiffScope("HEAD").changed_lines(git_repo / "new.dat") == frozenset()

    def test_EmptyCopyOfEmptyFile_ReportsLineOne(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "")
        added = git_repo / "new.py"
        _ = added.write_text("", encoding="utf-8")
        git("add", "new.py")
        assert DiffScope("HEAD").changed_lines(added) == frozenset({1})

    def test_Scope_FindsMovesOncePerRepository(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        added = git_repo / "added.py"
        _ = added.write_text("x = 1\n", encoding="utf-8")
        git("add", "added.py")
        scope = DiffScope("HEAD")
        assert scope.changed_lines(added) == frozenset({1})
        git("mv", "old.py", "new.py")
        renamed = git_repo / "new.py"
        assert scope.changed_lines(renamed) == frozenset({1, 2, 3})
        assert DiffScope("HEAD").changed_lines(renamed) == frozenset()

    def test_ColorDiffAlways_ReportsEditedRenameLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        git("config", "color.diff", "always")
        git("mv", "old.py", "new.py")
        renamed = git_repo / "new.py"
        _ = renamed.write_text("a = 1\nb = 22\nc = 3\n", encoding="utf-8")
        assert DiffScope("HEAD").changed_lines(renamed) == frozenset({2})

    def test_RenameBesideIdenticalAddition_ReportsNoLinesForEither(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        git("mv", "old.py", "aaa.py")
        _ = (git_repo / "zzz.py").write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
        git("add", "zzz.py")
        scope = DiffScope("HEAD")
        assert scope.changed_lines(git_repo / "aaa.py") == frozenset()
        assert scope.changed_lines(git_repo / "zzz.py") == frozenset()

    def test_EditedRenameMarkedNoDiff_ReportsTheEditedLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = (git_repo / ".gitattributes").write_text("*.py -diff\n", encoding="utf-8")
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        git("mv", "old.py", "new.py")
        renamed = git_repo / "new.py"
        _ = renamed.write_text("a = 1\nb = 22\nc = 3\n", encoding="utf-8")
        assert DiffScope("HEAD").changed_lines(renamed) == frozenset({2})

    def test_InterHunkContextSetting_KeepsHunksApart(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        content = "a\nb\nc\nd\ne\n"
        target = _commit_file(git_repo, git, "m.txt", content)
        _ = _commit_file(git_repo, git, "old.txt", content)
        git("config", "diff.interHunkContext", "5")
        _ = target.write_text("a\nB\nc\nD\ne\n", encoding="utf-8")
        git("mv", "old.txt", "new.txt")
        renamed = git_repo / "new.txt"
        _ = renamed.write_text("a\nB\nc\nD\ne\n", encoding="utf-8")
        scope = DiffScope("HEAD")
        assert scope.changed_lines(target) == frozenset({2, 4})
        assert scope.changed_lines(renamed) == frozenset({2, 4})

    def test_BaseNamedLikeTrackedDirectory_ReportsNoLinesForRename(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        (git_repo / "pkg").mkdir()
        _ = (git_repo / "pkg" / "x.py").write_text("x = 1\n", encoding="utf-8")
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        git("branch", "pkg")
        git("mv", "old.py", "new.py")
        assert DiffScope("pkg").changed_lines(git_repo / "new.py") == frozenset()

    def test_UnchangedTrackedFile_ReturnsEmptySet(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        target = _commit_file(git_repo, git, "m.py", "a = 1\n")
        assert DiffScope("HEAD").changed_lines(target) == frozenset()

    def test_UntrackedFile_ReturnsNone(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "tracked.py", "a = 1\n")
        untracked = git_repo / "new.py"
        _ = untracked.write_text("a = 1\n", encoding="utf-8")
        assert DiffScope("HEAD").changed_lines(untracked) is None

    def test_UnknownBase_ReturnsNone(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        target = _commit_file(git_repo, git, "m.py", "a = 1\n")
        assert DiffScope("no-such-ref").changed_lines(target) is None


class TestResolveDiffBase:
    def test_KnownRef_IsReturnedUnchanged(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = (git_repo / "m.py").write_text("a = 1\n", encoding="utf-8")
        git("add", "m.py")
        git("commit", "-m", "base")
        assert resolve_diff_base(git_repo, "HEAD") == "HEAD"

    def test_UnknownRef_ReturnsNone(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = (git_repo / "m.py").write_text("a = 1\n", encoding="utf-8")
        git("add", "m.py")
        git("commit", "-m", "base")
        assert resolve_diff_base(git_repo, "no-such-ref") is None

    def test_NoRefRequested_ResolvesTheDefaultBranchMergeBase(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = (git_repo / "m.py").write_text("a = 1\n", encoding="utf-8")
        git("add", "m.py")
        git("commit", "-m", "base")
        git("branch", "-M", "main")
        git("checkout", "-b", "feature")
        _ = (git_repo / "m.py").write_text("a = 2\n", encoding="utf-8")
        git("commit", "-am", "change")
        head_of_main = _rev("main", git_repo)
        assert resolve_diff_base(git_repo, None) == head_of_main

    def test_NoDefaultBranch_ReturnsNone(self, tmp_path: Path) -> None:
        assert resolve_diff_base(tmp_path, None) is None


def _commit_file(
    git_repo: Path, git: Callable[..., None], name: str, content: str
) -> Path:
    target = git_repo / name
    _ = target.write_text(content, encoding="utf-8")
    git("add", name)
    git("commit", "-m", "base")
    return target


def _rev(ref: str, cwd: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", ref], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout.strip()
