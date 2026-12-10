import tomllib
from pathlib import Path
from typing import Any, BinaryIO

import pytest

from repostyle.rules import (
    RS_SHOULD_BE_PRIVATE,
    RS_TEST_ONLY_NAME,
    check_should_be_private,
    check_test_only_name,
)
from repostyle.runner import lint_package

# A module whose public `run` (exported) calls a public `helper` that no other
# module references: `helper` leaked public scope.
_LEAKED = """\
__all__ = ["run"]


def helper():
    return 1


def run():
    return helper()
"""


class TestCheckShouldBePrivate:
    def test_PublicNameUsedOnlyInOwnModule_FlagsViolation(self, tmp_path: Path) -> None:
        files = _pkg(tmp_path, {"mod.py": _LEAKED})
        violations = list(check_should_be_private(files))
        assert len(violations) == 1
        path, violation = violations[0]
        assert path.name == "mod.py"
        assert violation.rule == RS_SHOULD_BE_PRIVATE
        assert "helper" in violation.message

    def test_NameInLeafModuleDunderAll_FlagsViolation(self, tmp_path: Path) -> None:
        exported = _LEAKED.replace('["run"]', '["run", "helper"]')
        files = _pkg(tmp_path, {"mod.py": exported})
        assert [v.rule for _, v in check_should_be_private(files)] == [
            RS_SHOULD_BE_PRIVATE
        ]

    def test_NameInPublicModuleDunderAll_NoViolation(self, tmp_path: Path) -> None:
        exported = _LEAKED.replace('["run"]', '["run", "helper"]')
        files = _pkg(
            tmp_path,
            {"mod.py": exported},
            pyproject='[tool.repostyle]\npublic-modules = ["src/pkg/mod.py"]\n',
        )
        assert list(check_should_be_private(files)) == []

    def test_DunderAllOfStarImportedModule_NoViolation(self, tmp_path: Path) -> None:
        exported = _LEAKED.replace('["run"]', '["run", "helper"]')
        files = _pkg(
            tmp_path,
            {"mod.py": exported, "__init__.py": "from .mod import *\n"},
        )
        assert list(check_should_be_private(files)) == []

    def test_StarImportedModuleWithoutDunderAll_NoViolation(
        self, tmp_path: Path
    ) -> None:
        files = _pkg(
            tmp_path,
            {
                "mod.py": _LEAKED.replace('__all__ = ["run"]\n', ""),
                "__init__.py": "from pkg.mod import *\n",
            },
        )
        assert list(check_should_be_private(files)) == []

    def test_ChainedStarImport_NoViolation(self, tmp_path: Path) -> None:
        files = _pkg(
            tmp_path,
            {
                "mod.py": _LEAKED.replace('__all__ = ["run"]\n', ""),
                "api.py": "from .mod import *\n",
                "__init__.py": "from .api import *\n",
            },
        )
        assert list(check_should_be_private(files)) == []

    def test_ConstantUsedOnlyInOwnModule_FlagsViolation(self, tmp_path: Path) -> None:
        source = "LIMIT = 3\n\n\ndef run():\n    return LIMIT\n"
        files = _pkg(tmp_path, {"mod.py": source})
        violations = list(check_should_be_private(files))
        assert [(v.line, v.rule) for _, v in violations] == [(1, RS_SHOULD_BE_PRIVATE)]
        assert "LIMIT" in violations[0][1].message

    def test_LowercaseModuleVariable_NoViolation(self, tmp_path: Path) -> None:
        source = "limit = 3\n\n\ndef _run():\n    return limit\n"
        files = _pkg(tmp_path, {"mod.py": source})
        assert list(check_should_be_private(files)) == []

    def test_NameImportedBySibling_NoViolation(self, tmp_path: Path) -> None:
        sibling = "from pkg.mod import helper\n\n\ndef go():\n    return helper()\n"
        files = _pkg(tmp_path, {"mod.py": _LEAKED, "other.py": sibling})
        assert list(check_should_be_private(files)) == []

    def test_NameAccessedAsAttributeInSibling_NoViolation(self, tmp_path: Path) -> None:
        sibling = "import pkg.mod\n\n\nx = pkg.mod.helper\n"
        files = _pkg(tmp_path, {"mod.py": _LEAKED, "other.py": sibling})
        assert list(check_should_be_private(files)) == []

    def test_NameReexportedFromPublicModule_NoViolation(self, tmp_path: Path) -> None:
        files = _pkg(
            tmp_path,
            {"mod.py": _LEAKED},
            pyproject='[tool.repostyle]\npublic-modules = ["src/pkg/mod.py"]\n',
        )
        assert list(check_should_be_private(files)) == []

    def test_UnderscorePrefixedName_NoViolation(self, tmp_path: Path) -> None:
        private = _LEAKED.replace("helper", "_helper")
        files = _pkg(tmp_path, {"mod.py": private})
        assert list(check_should_be_private(files)) == []

    def test_UnusedPublicName_NoViolation(self, tmp_path: Path) -> None:
        orphan = _LEAKED.replace("return helper()", "return 2")
        files = _pkg(tmp_path, {"mod.py": orphan})
        assert list(check_should_be_private(files)) == []

    def test_EntryPointFunction_NoViolation(self, tmp_path: Path) -> None:
        cli = "def main():\n    return 0\n\n\nif __name__ == '__main__':\n    main()\n"
        files = _pkg(
            tmp_path,
            {"cli.py": cli},
            pyproject='[project.scripts]\nmytool = "pkg.cli:main"\n',
        )
        assert list(check_should_be_private(files)) == []

    def test_NonUtf8PyprojectBesideRepostyleToml_ReadsAsNoEntryPoints(
        self, tmp_path: Path
    ) -> None:
        files = _pkg(tmp_path, {"mod.py": _LEAKED})
        _ = (tmp_path / "repostyle.toml").write_text("", encoding="utf-8")
        _ = (tmp_path / "pyproject.toml").write_bytes(
            b'[project.scripts]\nmytool = "pkg.mod:helper"\n# \xff\n'
        )
        violations = list(check_should_be_private(files))
        assert [v.rule for _, v in violations] == [RS_SHOULD_BE_PRIVATE]

    def test_LoneCarriageReturnPyproject_IsParsedOncePerVersion(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        files = _pkg(tmp_path, {"mod.py": _LEAKED})
        _ = (tmp_path / "repostyle.toml").write_text("", encoding="utf-8")
        pyproject = tmp_path / "pyproject.toml"
        _ = pyproject.write_bytes(b'[project.scripts]\rmytool = "pkg.mod:helper"\r')
        parses: list[str] = []
        load, loads = tomllib.load, tomllib.loads

        def counting_load(file: BinaryIO) -> dict[str, Any]:
            if file.name == str(pyproject):
                parses.append("strict")
            return load(file)

        def counting_loads(text: str) -> dict[str, Any]:
            parses.append("text")
            return loads(text)

        monkeypatch.setattr(tomllib, "load", counting_load)
        monkeypatch.setattr(tomllib, "loads", counting_loads)
        repeated = [list(check_should_be_private(files)) for _ in range(10)]
        _ = pyproject.write_bytes(b'[project.scripts]\rmytool = "pkg.mod:run"\r')
        rewritten = list(check_should_be_private(files))
        assert repeated == [[]] * 10
        assert [v.rule for _, v in rewritten] == [RS_SHOULD_BE_PRIVATE]
        assert parses == ["strict", "text", "strict", "text"]

    def test_NameInPublicNamesAllowlist_NoViolation(self, tmp_path: Path) -> None:
        files = _pkg(
            tmp_path,
            {"mod.py": _LEAKED},
            pyproject='[tool.repostyle]\npublic-names = ["helper"]\n',
        )
        assert list(check_should_be_private(files)) == []

    def test_NameCarryingPublicDecorator_NoViolation(self, tmp_path: Path) -> None:
        decorated = _LEAKED.replace("def helper():", "@fixture\ndef helper():")
        files = _pkg(
            tmp_path,
            {"mod.py": decorated},
            pyproject='[tool.repostyle]\npublic-decorators = ["fixture"]\n',
        )
        assert list(check_should_be_private(files)) == []

    @pytest.mark.parametrize(
        "source",
        [
            "class Item:\n    pass\n\n\ndef run() -> Item:\n    return Item()\n",
            "class Item:\n    pass\n\n\ndef run(item: 'Item | None'):\n"
            + "    return Item()\n",
            "class Item:\n    pass\n\n\nclass Batch:\n    items: list[Item]\n"
            + "\n\ndef run() -> Batch:\n    return Batch()\n\n\nItem()\n",
            "class Item:\n    pass\n\n\nclass Batch:\n"
            + "    def __init__(self, item: Item):\n        pass\n\n\n"
            + "def run() -> Batch:\n    return Batch(Item())\n",
            "class Item:\n    pass\n\n\nclass Batch:\n"
            + "    def first(self) -> Item:\n        return Item()\n\n\n"
            + "def run() -> Batch:\n    return Batch()\n",
            "from typing import overload\n\n\nclass Item:\n    pass\n\n\n"
            + "@overload\ndef run(x: int) -> Item: ...\n\n\n"
            + "@overload\ndef run(x: str) -> None: ...\n\n\n"
            + "def run(x):\n    return Item()\n",
        ],
        ids=["return", "string", "field", "constructor", "method", "overload"],
    )
    def test_TypeInPublicSignature_NoViolation(
        self, tmp_path: Path, source: str
    ) -> None:
        caller = "from pkg.mod import run\n\n\nrun()\n"
        files = _pkg(tmp_path, {"mod.py": source, "caller.py": caller})
        assert list(check_should_be_private(files)) == []

    @pytest.mark.parametrize(
        ("source", "flagged"),
        [
            (
                "class Item:\n    pass\n\n\ndef run() -> Item:\n"
                + "    return Item()\n\n\ndef go():\n    return run()\n",
                {"Item", "run"},
            ),
            (
                "class Item:\n    pass\n\n\nclass Batch:\n"
                + "    def _first(self) -> Item:\n        return Item()\n\n\n"
                + "def go() -> Batch:\n    return Batch()\n",
                {"Item"},
            ),
        ],
        ids=["signature-of-local-function", "private-method"],
    )
    def test_TypeOutsidePublicSignature_FlagsViolation(
        self, tmp_path: Path, source: str, flagged: set[str]
    ) -> None:
        caller = "from pkg.mod import go\n\n\ngo()\n"
        files = _pkg(tmp_path, {"mod.py": source, "caller.py": caller})
        names = {v.message.split("'")[1] for _, v in check_should_be_private(files)}
        assert names == flagged

    @pytest.mark.parametrize(
        "source",
        [
            "class StaleError(ValueError):\n    pass\n\n\n"
            + "def _check():\n    raise StaleError\n",
            "class Base(Exception):\n    pass\n\n\nclass Stale(Base):\n    pass\n"
            + "\n\ndef _check():\n    raise Stale\n",
            "import errors\n\n\nclass StaleError(errors.BaseError):\n    pass\n"
            + "\n\ndef _check():\n    raise StaleError\n",
            "class Detail:\n    pass\n\n\nclass StaleError(ValueError):\n"
            + "    def __init__(self, detail: Detail):\n        pass\n\n\n"
            + "def _check():\n    raise StaleError(Detail())\n",
        ],
        ids=["builtin-base", "local-base", "imported-base", "argument-type"],
    )
    def test_ExceptionClass_NoViolation(self, tmp_path: Path, source: str) -> None:
        files = _pkg(tmp_path, {"mod.py": source})
        assert list(check_should_be_private(files)) == []


# A production module whose `is_valid` only the test module calls; `parse` is
# imported by a sibling production module, which also makes `codes` live.
_CODES = """\
def parse(text):
    return text.strip()


def is_valid(text):
    return bool(text)
"""

_CALLER = "from pkg.codes import parse\n\n\ndef load(text):\n    return parse(text)\n"

_CODES_TEST = """\
from pkg.codes import is_valid, parse


def test_parse():
    assert parse(" a ") == "a"
    assert is_valid("a")
"""


class TestCheckTestOnlyName:
    def test_NameReferencedOnlyByTests_FlagsViolation(self, tmp_path: Path) -> None:
        files = _pkg(tmp_path, {"codes.py": _CODES, "caller.py": _CALLER})
        files += _tests(tmp_path, {"test_codes.py": _CODES_TEST})
        violations = list(check_test_only_name(files))
        assert [(path.name, v.rule, v.line) for path, v in violations] == [
            ("codes.py", RS_TEST_ONLY_NAME, 5)
        ]
        assert "is_valid" in violations[0][1].message

    def test_ConstantReferencedOnlyByTests_FlagsViolation(self, tmp_path: Path) -> None:
        codes = _CODES + "\n\nPREFIX = 'x-'\n"
        test = _CODES_TEST + "    assert PREFIX\n"
        test = test.replace("import is_valid,", "import PREFIX, is_valid,")
        files = _pkg(tmp_path, {"codes.py": codes, "caller.py": _CALLER})
        files += _tests(tmp_path, {"test_codes.py": test})
        names = {v.message.split("'")[1] for _, v in check_test_only_name(files)}
        assert names == {"is_valid", "PREFIX"}

    def test_NameAlsoUsedInProduction_NoViolation(self, tmp_path: Path) -> None:
        caller = _CALLER + "\n\ndef check(text):\n    return is_valid(text)\n"
        caller = caller.replace("import parse", "import is_valid, parse")
        files = _pkg(tmp_path, {"codes.py": _CODES, "caller.py": caller})
        files += _tests(tmp_path, {"test_codes.py": _CODES_TEST})
        assert list(check_test_only_name(files)) == []

    def test_NameUsedInOwnModule_NoViolation(self, tmp_path: Path) -> None:
        codes = _CODES.replace("return text.strip()", "return is_valid(text)")
        files = _pkg(tmp_path, {"codes.py": codes, "caller.py": _CALLER})
        files += _tests(tmp_path, {"test_codes.py": _CODES_TEST})
        assert list(check_test_only_name(files)) == []

    def test_ModuleNoProductionCodeImports_NoViolation(self, tmp_path: Path) -> None:
        files = _pkg(tmp_path, {"codes.py": _CODES})
        files += _tests(tmp_path, {"test_codes.py": _CODES_TEST})
        assert list(check_test_only_name(files)) == []

    def test_NameInPublicModule_NoViolation(self, tmp_path: Path) -> None:
        files = _pkg(
            tmp_path,
            {"codes.py": _CODES, "caller.py": _CALLER},
            pyproject='[tool.repostyle]\npublic-modules = ["src/pkg/codes.py"]\n',
        )
        files += _tests(tmp_path, {"test_codes.py": _CODES_TEST})
        assert list(check_test_only_name(files)) == []

    def test_DecoratedName_NoViolation(self, tmp_path: Path) -> None:
        codes = _CODES.replace("def is_valid", "@registry.command()\ndef is_valid")
        files = _pkg(tmp_path, {"codes.py": codes, "caller.py": _CALLER})
        files += _tests(tmp_path, {"test_codes.py": _CODES_TEST})
        assert list(check_test_only_name(files)) == []

    def test_ImportedThroughParentPackage_FlagsViolation(self, tmp_path: Path) -> None:
        sub_caller = (
            "from ..codes import parse\n\n\ndef load(text):\n    return parse(text)\n"
        )
        files = _pkg(tmp_path, {"codes.py": _CODES})
        nested = tmp_path / "src" / "pkg" / "sub"
        nested.mkdir()
        _ = (nested / "caller.py").write_text(sub_caller, encoding="utf-8")
        files.append((nested / "caller.py", sub_caller))
        files += _tests(tmp_path, {"test_codes.py": _CODES_TEST})
        names = [v.message.split("'")[1] for _, v in check_test_only_name(files)]
        assert names == ["is_valid"]

    def test_UnreferencedName_NoViolation(self, tmp_path: Path) -> None:
        files = _pkg(tmp_path, {"codes.py": _CODES, "caller.py": _CALLER})
        assert list(check_test_only_name(files)) == []


class TestLintPackage:
    def test_FindingsScopedToInvocationPaths(self, tmp_path: Path) -> None:
        files = _pkg(
            tmp_path,
            {
                "alpha.py": _LEAKED.replace("helper", "alpha_only"),
                "beta.py": _LEAKED.replace("helper", "beta_only"),
            },
        )
        alpha = next(path for path, _ in files if path.name == "alpha.py")
        findings = lint_package([alpha], {RS_SHOULD_BE_PRIVATE})
        assert set(findings) == {alpha.resolve()}
        assert findings[alpha.resolve()][0].rule == RS_SHOULD_BE_PRIVATE

    def test_PackageUnderDotDirectoryAncestor_StillScanned(
        self, tmp_path: Path
    ) -> None:
        root = tmp_path / ".worktrees" / "repo"
        root.mkdir(parents=True)
        files = _pkg(root, {"mod.py": _LEAKED})
        mod = next(path for path, _ in files if path.name == "mod.py")
        assert mod.resolve() in lint_package([mod], {RS_SHOULD_BE_PRIVATE})

    def test_SuppressionDirectiveDropsFinding(self, tmp_path: Path) -> None:
        suppressed = _LEAKED.replace(
            "def helper():", "def helper():  # style: ignore[RS029]"
        )
        files = _pkg(tmp_path, {"mod.py": suppressed})
        mod = next(path for path, _ in files if path.name == "mod.py")
        assert lint_package([mod], {RS_SHOULD_BE_PRIVATE}) == {}

    def test_RuleNotEnabled_NoWork(self, tmp_path: Path) -> None:
        files = _pkg(tmp_path, {"mod.py": _LEAKED})
        mod = next(path for path, _ in files if path.name == "mod.py")
        assert lint_package([mod], set()) == {}

    def test_RepostyleOwnSource_HasNoLeakedInternalName(self) -> None:
        """Dogfoods RS029 and RS077 over repostyle's own source like the hook.

        Pins that no public symbol leaks internal-only scope or lives on tests.
        """
        package = Path(__file__).resolve().parents[2] / "src" / "repostyle"
        sources = [
            path for path in package.rglob("*.py") if "__pycache__" not in path.parts
        ]
        assert package / "__init__.py" in sources
        assert lint_package(sources, {RS_SHOULD_BE_PRIVATE, RS_TEST_ONLY_NAME}) == {}


def _pkg(
    tmp_path: Path, modules: dict[str, str], pyproject: str = ""
) -> list[tuple[Path, str]]:
    """Writes a `pkg` package under `tmp_path/src` and returns its files."""
    _ = (tmp_path / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    package = tmp_path / "src" / "pkg"
    package.mkdir(parents=True)
    _ = (package / "__init__.py").write_text("", encoding="utf-8")
    files: list[tuple[Path, str]] = []
    for name, source in modules.items():
        path = package / name
        _ = path.write_text(source, encoding="utf-8")
        files.append((path, source))
    return files


def _tests(tmp_path: Path, modules: dict[str, str]) -> list[tuple[Path, str]]:
    """Writes test modules under `tmp_path/tests` and returns their files."""
    directory = tmp_path / "tests"
    directory.mkdir(exist_ok=True)
    files: list[tuple[Path, str]] = []
    for name, source in modules.items():
        path = directory / name
        _ = path.write_text(source, encoding="utf-8")
        files.append((path, source))
    return files
