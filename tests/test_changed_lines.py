import subprocess
from collections.abc import Callable
from pathlib import Path

from repostyle.changed_lines import changed_lines, resolve_diff_base


class TestChangedLines:
    def test_ModifiedLine_ReportsThatLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        target = git_repo / "m.py"
        _ = target.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
        git("add", "m.py")
        git("commit", "-m", "base")
        _ = target.write_text("a = 1\nb = 22\nc = 3\n", encoding="utf-8")
        assert changed_lines(target, "HEAD") == frozenset({2})

    def test_AddedLines_ReportsEachNewLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        target = _commit_file(git_repo, git, "m.py", "a = 1\n")
        _ = target.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
        assert changed_lines(target, "HEAD") == frozenset({2, 3})

    def test_AddedEmptyFile_ReportsLineOne(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "tracked.py", "a = 1\n")
        added = git_repo / "new.py"
        _ = added.write_text("", encoding="utf-8")
        git("add", "new.py")
        assert changed_lines(added, "HEAD") == frozenset({1})

    def test_PureRename_ReportsNoLines(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        (git_repo / "pkg").mkdir()
        git("mv", "old.py", "pkg/new.py")
        assert changed_lines(git_repo / "pkg" / "new.py", "HEAD") == frozenset()

    def test_EditedRename_ReportsOnlyTheEditedLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        git("mv", "old.py", "new.py")
        renamed = git_repo / "new.py"
        _ = renamed.write_text("a = 1\nb = 22\nc = 3\n", encoding="utf-8")
        assert changed_lines(renamed, "HEAD") == frozenset({2})

    def test_PureCopy_ReportsNoLines(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        copy = git_repo / "copy.py"
        _ = copy.write_text("a = 1\nb = 2\nc = 3\n", encoding="utf-8")
        git("add", "copy.py")
        assert changed_lines(copy, "HEAD") == frozenset()

    def test_NewFileResemblingExisting_ReportsEveryLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        source = "import os\nimport sys\n\n\ndef main():\n    return 1\n"
        _ = _commit_file(git_repo, git, "a.py", source)
        added = git_repo / "b.py"
        _ = added.write_text(source.replace("main", "helper"), encoding="utf-8")
        git("add", "b.py")
        assert changed_lines(added, "HEAD") == frozenset(range(1, 7))

    def test_AddedFileBesideRename_ReportsEveryLine(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "old.py", "a = 1\nb = 2\nc = 3\n")
        git("mv", "old.py", "moved.py")
        added = git_repo / "new.py"
        _ = added.write_text("x = 1\ny = 2\n", encoding="utf-8")
        git("add", "new.py")
        assert changed_lines(added, "HEAD") == frozenset({1, 2})

    def test_UnchangedTrackedFile_ReturnsEmptySet(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        target = _commit_file(git_repo, git, "m.py", "a = 1\n")
        assert changed_lines(target, "HEAD") == frozenset()

    def test_UntrackedFile_ReturnsNone(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        _ = _commit_file(git_repo, git, "tracked.py", "a = 1\n")
        untracked = git_repo / "new.py"
        _ = untracked.write_text("a = 1\n", encoding="utf-8")
        assert changed_lines(untracked, "HEAD") is None

    def test_UnknownBase_ReturnsNone(
        self, git_repo: Path, git: Callable[..., None]
    ) -> None:
        target = _commit_file(git_repo, git, "m.py", "a = 1\n")
        assert changed_lines(target, "no-such-ref") is None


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
