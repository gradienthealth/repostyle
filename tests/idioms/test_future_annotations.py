from pathlib import Path

import pytest

from repostyle.rules import (
    RS_FUTURE_ANNOTATIONS_IMPORT,
    check_future_annotations_import,
)

_PY314 = '[project]\nname = "pkg"\nrequires-python = ">=3.14"\n'
_FUTURE_IMPORT = '"""Module."""\n\nfrom __future__ import annotations\n\nx: int = 1\n'


class TestCheckFutureAnnotationsImport:
    @pytest.mark.parametrize(
        ("source", "column"),
        [
            pytest.param(_FUTURE_IMPORT, 24, id="plain"),
            pytest.param(
                "from __future__ import annotations as deferred\n", 24, id="aliased"
            ),
            pytest.param(
                "from __future__ import division, annotations\n", 34, id="combined"
            ),
            pytest.param(
                "from __future__ import (\n    annotations,\n)\n", 5, id="parenthesized"
            ),
        ],
    )
    def test_AnnotationsFutureImport_FlagsTheName(
        self, tmp_path: Path, source: str, column: int
    ) -> None:
        target = _module(tmp_path, source)
        violations = list(check_future_annotations_import(target, source))
        assert [(v.rule, v.col) for v in violations] == [
            (RS_FUTURE_ANNOTATIONS_IMPORT, column)
        ]

    def test_NfkcEquivalentSpelling_FlagsViolation(self, tmp_path: Path) -> None:
        source = '"""Module."""\nfrom __\uff46uture__ import annotations\n'
        target = _module(tmp_path, source)
        violations = list(check_future_annotations_import(target, source))
        assert [(v.rule, v.line) for v in violations] == [
            (RS_FUTURE_ANNOTATIONS_IMPORT, 2)
        ]

    def test_AnnotationsFutureImport_ReportsItsLine(self, tmp_path: Path) -> None:
        target = _module(tmp_path, _FUTURE_IMPORT)
        violations = list(check_future_annotations_import(target, _FUTURE_IMPORT))
        assert [v.line for v in violations] == [3]

    @pytest.mark.parametrize(
        "source",
        [
            "from __future__ import division\n",
            "import annotations\n",
            "from annotations import __future__\n",
            'TEXT = "from __future__ import annotations"\n',
            "from .__future__ import annotations\n",
        ],
        ids=[
            "other_feature",
            "plain_module",
            "swapped_names",
            "string_literal",
            "relative_sibling_module",
        ],
    )
    def test_NoAnnotationsFutureImport_NoViolation(
        self, tmp_path: Path, source: str
    ) -> None:
        target = _module(tmp_path, source)
        assert list(check_future_annotations_import(target, source)) == []

    @pytest.mark.parametrize(
        "pyproject",
        [
            '[project]\nname = "pkg"\nrequires-python = ">=3.13"\n',
            '[project]\nname = "pkg"\n',
            '[project]\nrequires-python = ">=3.14"\n[tool.ruff]\ntarget-version = "py313"\n',
            '[project\nrequires-python = ">=3.14"\n',
        ],
        ids=["requires_313", "no_target", "ruff_target_wins", "malformed_toml"],
    )
    def test_TargetBelow314OrUnknown_NoViolation(
        self, tmp_path: Path, pyproject: str
    ) -> None:
        target = _module(tmp_path, _FUTURE_IMPORT, pyproject)
        assert list(check_future_annotations_import(target, _FUTURE_IMPORT)) == []

    @pytest.mark.parametrize(
        "pyproject",
        [
            '[project]\nname = "pkg"\n[tool.ruff]\ntarget-version = "py314"\n',
            '[project]\nname = "pkg"\nrequires-python = ">=3.15"\n',
        ],
        ids=["ruff_target", "later_target"],
    )
    def test_Target314OrLater_FlagsViolation(
        self, tmp_path: Path, pyproject: str
    ) -> None:
        target = _module(tmp_path, _FUTURE_IMPORT, pyproject)
        violations = list(check_future_annotations_import(target, _FUTURE_IMPORT))
        assert [v.line for v in violations] == [3]

    def test_NoPyproject_NoViolation(self, tmp_path: Path) -> None:
        target = tmp_path / "mod.py"
        _ = target.write_text(_FUTURE_IMPORT, encoding="utf-8")
        assert list(check_future_annotations_import(target, _FUTURE_IMPORT)) == []

    def test_StubFile_NoViolation(self, tmp_path: Path) -> None:
        target = _module(tmp_path, _FUTURE_IMPORT).with_suffix(".pyi")
        assert list(check_future_annotations_import(target, _FUTURE_IMPORT)) == []


def _module(tmp_path: Path, source: str, pyproject: str = _PY314) -> Path:
    _ = (tmp_path / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    target = tmp_path / "src" / "pkg" / "mod.py"
    target.parent.mkdir(parents=True)
    _ = target.write_text(source, encoding="utf-8")
    return target
