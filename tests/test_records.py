from pathlib import Path

import pytest

from repostyle.explain import explain_rule
from repostyle.rules import (
    RS_RECORD_UNPACKED_TO_TUPLE,
    check_record_unpacked_to_tuple,
)
from repostyle.runner import lint_package, resolve_enabled_rules

_SCANNER_DATACLASS = """\
from dataclasses import dataclass


@dataclass(frozen=True)
class ScannerKey:
    manufacturer: str
    model: str
    serial_number: str
"""


class TestCheckRecordUnpackedToTuple:
    @pytest.mark.parametrize(
        ("lookup", "expected_line"),
        [
            pytest.param(
                "from pkg.models import ScannerKey\n\n"
                "def key_of(scanner: ScannerKey) -> tuple[str, str, str]:\n"
                "    return (scanner.manufacturer, scanner.model, "
                "scanner.serial_number)\n",
                4,
                id="parameter-annotation",
            ),
            pytest.param(
                "from pkg.models import ScannerKey\n\n"
                "def key_of(scanner: ScannerKey | None):\n"
                "    if scanner is None:\n"
                "        return None\n"
                "    return (scanner.manufacturer, scanner.model, "
                "scanner.serial_number)\n",
                6,
                id="optional-pipe-annotation",
            ),
            pytest.param(
                "from typing import Optional\n"
                "from pkg.models import ScannerKey\n\n"
                "def key_of(scanner: Optional[ScannerKey]):\n"
                "    return (scanner.manufacturer, scanner.model, "
                "scanner.serial_number)\n",
                5,
                id="typing-optional-annotation",
            ),
            pytest.param(
                "from pkg.models import ScannerKey\n\n"
                'def key_of(scanner: "ScannerKey"):\n'
                "    return (scanner.manufacturer, scanner.model, "
                "scanner.serial_number)\n",
                4,
                id="string-annotation",
            ),
            pytest.param(
                "from pkg.models import ScannerKey\n\n"
                "def key_of(raw):\n"
                "    scanner: ScannerKey = raw\n"
                "    return (scanner.manufacturer, scanner.model, "
                "scanner.serial_number)\n",
                5,
                id="local-annotation",
            ),
            pytest.param(
                "from pkg.models import ScannerKey\n\n"
                "def key_of(a: str, b: str, c: str):\n"
                "    scanner = ScannerKey(a, b, c)\n"
                "    return (scanner.manufacturer, scanner.model, "
                "scanner.serial_number)\n",
                5,
                id="local-constructor-call",
            ),
            pytest.param(
                "from collections.abc import Sequence\n"
                "from pkg.models import ScannerKey\n\n"
                "def keys_of(scanners: Sequence[ScannerKey]):\n"
                "    out = []\n"
                "    for scanner in scanners:\n"
                "        out.append((scanner.manufacturer, scanner.model, "
                "scanner.serial_number))\n"
                "    return out\n",
                7,
                id="for-target-over-sequence",
            ),
            pytest.param(
                "from pkg.models import ScannerKey\n\n"
                "def keys_of(scanners: tuple[ScannerKey, ...]):\n"
                "    return [\n"
                "        (scanner.manufacturer, scanner.model, "
                "scanner.serial_number)\n"
                "        for scanner in scanners\n"
                "    ]\n",
                5,
                id="comprehension-target-over-tuple-iterable",
            ),
        ],
    )
    def test_VerifiedDataclassReceiver_IsFlagged(
        self, tmp_path: Path, lookup: str, expected_line: int
    ) -> None:
        files = _pkg(
            tmp_path,
            {"models.py": _SCANNER_DATACLASS, "lookup.py": lookup},
        )

        findings = list(check_record_unpacked_to_tuple(files))

        assert [(p.name, v.rule, v.line) for p, v in findings] == [
            ("lookup.py", RS_RECORD_UNPACKED_TO_TUPLE, expected_line)
        ]
        message = findings[0][1].message
        assert "'ScannerKey'" in message
        assert "pass or compare 'scanner' itself" in message
        assert "astuple" not in message

    def test_NamedTupleExactFields_IsFlagged(self, tmp_path: Path) -> None:
        files = _pkg(
            tmp_path,
            {
                "models.py": (
                    "from typing import NamedTuple\n\n"
                    "class Pair(NamedTuple):\n"
                    "    left: str\n"
                    "    right: str\n\n"
                    "def unpack(pair: Pair) -> tuple[str, str]:\n"
                    "    return (pair.left, pair.right)\n"
                ),
            },
        )

        findings = list(check_record_unpacked_to_tuple(files))

        assert [(p.name, v.rule, v.line) for p, v in findings] == [
            ("models.py", RS_RECORD_UNPACKED_TO_TUPLE, 8)
        ]
        message = findings[0][1].message
        assert "'Pair'" in message
        assert "pass or compare 'pair' itself" in message

    def test_ClassVarInitVarAndKwOnly_ExcludedFromRecordFields(
        self, tmp_path: Path
    ) -> None:
        files = _pkg(
            tmp_path,
            {
                "models.py": (
                    "from dataclasses import KW_ONLY, InitVar, dataclass\n"
                    "from typing import ClassVar\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Building:\n"
                    "    version: ClassVar[int] = 1\n"
                    "    raw: InitVar[str] = ''\n"
                    "    _: KW_ONLY\n"
                    "    institution: str\n"
                    "    building_id: str\n\n"
                    "def key_of(item: Building) -> tuple[str, str]:\n"
                    "    return (item.institution, item.building_id)\n"
                ),
            },
        )

        findings = list(check_record_unpacked_to_tuple(files))

        assert [(p.name, v.rule, v.line) for p, v in findings] == [
            ("models.py", RS_RECORD_UNPACKED_TO_TUPLE, 13)
        ]

    def test_BiggerRecordSharingFieldSubset_IsNotFlagged(self, tmp_path: Path) -> None:
        files = _pkg(
            tmp_path,
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class OwnerScopeReview:\n"
                    "    scope: str\n"
                    "    capability: str\n\n"
                    "@dataclass(frozen=True)\n"
                    "class CatalogEntry:\n"
                    "    entry_id: str\n"
                    "    scope: str\n"
                    "    capability: str\n"
                    "    purpose: str\n"
                ),
                "catalog.py": (
                    "from collections.abc import Sequence\n"
                    "from pkg.models import CatalogEntry, OwnerScopeReview\n\n"
                    "def pairs(entries: Sequence[CatalogEntry]):\n"
                    "    return {(entry.scope, entry.capability) for entry in entries}\n"
                ),
            },
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_UnverifiedReceiver_IsNotFlagged(self, tmp_path: Path) -> None:
        files = _pkg(
            tmp_path,
            {
                "models.py": _SCANNER_DATACLASS,
                "lookup.py": (
                    "def key_of(scanner):\n"
                    "    return (scanner.manufacturer, scanner.model, "
                    "scanner.serial_number)\n"
                ),
            },
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_InheritedDataclass_RequiresFullInheritedFieldOrder(
        self, tmp_path: Path
    ) -> None:
        files = _pkg(
            tmp_path,
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Base:\n"
                    "    first: str\n"
                    "    second: str\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Child(Base):\n"
                    "    first: str\n"
                    "    third: str\n\n"
                    "def partial(child: Child):\n"
                    "    return (child.first, child.third)\n\n"
                    "def full(child: Child):\n"
                    "    return (child.first, child.second, child.third)\n"
                ),
            },
        )

        findings = list(check_record_unpacked_to_tuple(files))

        assert [(p.name, v.rule, v.line) for p, v in findings] == [
            ("models.py", RS_RECORD_UNPACKED_TO_TUPLE, 17)
        ]

    def test_DataclassWithUnresolvableBase_IsSkipped(self, tmp_path: Path) -> None:
        files = _pkg(
            tmp_path,
            {
                "models.py": (
                    "from dataclasses import dataclass\n"
                    "from external import ExternalBase\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Child(ExternalBase):\n"
                    "    left: str\n"
                    "    right: str\n\n"
                    "def unpack(child: Child):\n"
                    "    return (child.left, child.right)\n"
                ),
            },
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    @pytest.mark.parametrize(
        "expression",
        [
            pytest.param("(scanner.manufacturer, scanner.model)", id="partial-fields"),
            pytest.param(
                "(scanner.model, scanner.manufacturer, scanner.serial_number)",
                id="reordered-fields",
            ),
            pytest.param(
                "(scanner.manufacturer, scanner.model, scanner.serial_number, "
                "scanner.extra)",
                id="extra-field",
            ),
            pytest.param(
                "(scanner.manufacturer, other.model, scanner.serial_number)",
                id="mixed-base-names",
            ),
            pytest.param(
                "(self.manufacturer, self.model, self.serial_number)",
                id="self-excluded",
            ),
            pytest.param(
                "(cls.manufacturer, cls.model, cls.serial_number)",
                id="cls-excluded",
            ),
        ],
    )
    def test_NonMatchingOrExcludedTuple_IsNotFlagged(
        self, tmp_path: Path, expression: str
    ) -> None:
        files = _pkg(
            tmp_path,
            {
                "models.py": _SCANNER_DATACLASS,
                "lookup.py": (
                    "from pkg.models import ScannerKey\n\n"
                    "def read(self, cls, scanner: ScannerKey, other: ScannerKey):\n"
                    f"    return {expression}\n"
                ),
            },
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_AssignmentTargetUnpackingAttributes_IsNotFlagged(
        self, tmp_path: Path
    ) -> None:
        files = _pkg(
            tmp_path,
            {
                "models.py": _SCANNER_DATACLASS,
                "assign.py": (
                    "from pkg.models import ScannerKey\n\n"
                    "def copy_into(dst: ScannerKey, values):\n"
                    "    dst.manufacturer, dst.model, dst.serial_number = values\n"
                ),
            },
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_SingleFieldRecordAndRegularClass_AreNotFlagged(
        self, tmp_path: Path
    ) -> None:
        files = _pkg(
            tmp_path,
            {
                "models.py": (
                    "from dataclasses import dataclass\n\n"
                    "@dataclass(frozen=True)\n"
                    "class Single:\n"
                    "    code: str\n\n"
                    "class Plain:\n"
                    "    left: str\n"
                    "    right: str\n\n"
                    "def read(one: Single, plain: Plain):\n"
                    "    return (one.code,), (plain.left, plain.right)\n"
                ),
            },
        )

        assert list(check_record_unpacked_to_tuple(files)) == []

    def test_TestFiles_AreSkipped(self, tmp_path: Path) -> None:
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text("[tool.repostyle]\n", encoding="utf-8")
        models = tmp_path / "src" / "pkg" / "models.py"
        models.parent.mkdir(parents=True)
        models.write_text(_SCANNER_DATACLASS, encoding="utf-8")
        test_file = tmp_path / "tests" / "test_lookup.py"
        test_file.parent.mkdir(parents=True)
        test_source = (
            "from pkg.models import ScannerKey\n\n"
            "def test_Unpack(scanner: ScannerKey):\n"
            "    assert (scanner.manufacturer, scanner.model, "
            "scanner.serial_number)\n"
        )
        test_file.write_text(test_source, encoding="utf-8")

        findings = list(
            check_record_unpacked_to_tuple(
                [(models, _SCANNER_DATACLASS), (test_file, test_source)]
            )
        )

        assert findings == []

    def test_InlineSuppression_SilencesFinding(self, tmp_path: Path) -> None:
        files = _pkg(
            tmp_path,
            {
                "models.py": _SCANNER_DATACLASS,
                "lookup.py": (
                    "from pkg.models import ScannerKey\n\n"
                    "def key_of(scanner: ScannerKey):\n"
                    "    return (scanner.manufacturer, scanner.model, "
                    f"scanner.serial_number)  # style: ignore[{RS_RECORD_UNPACKED_TO_TUPLE}]\n"
                ),
            },
        )
        lookup = files[1][0]

        assert lint_package([lookup], {RS_RECORD_UNPACKED_TO_TUPLE}) == {}

    def test_DefaultSelectionAndExplainCard_IncludeRule(self) -> None:
        assert RS_RECORD_UNPACKED_TO_TUPLE in resolve_enabled_rules(None)
        card = explain_rule(RS_RECORD_UNPACKED_TO_TUPLE)
        assert card is not None
        assert (
            f"{RS_RECORD_UNPACKED_TO_TUPLE}  record-unpacked-to-tuple  (warning)"
            in card
        )
        assert "astuple" not in card


def _pkg(tmp_path: Path, modules: dict[str, str]) -> list[tuple[Path, str]]:
    """Writes a minimal package under `tmp_path` and returns its file pairs."""
    (tmp_path / "pyproject.toml").write_text("[tool.repostyle]\n", encoding="utf-8")
    package = tmp_path / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    files: list[tuple[Path, str]] = []
    for name, source in modules.items():
        path = package / name
        path.write_text(source, encoding="utf-8")
        files.append((path, source))
    return files
