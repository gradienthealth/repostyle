from pathlib import Path

import pytest

from repostyle.rules import RS_BANNED_IMPORT_BY_PATH, check_banned_import_by_path

_BANNED_TABLE = '[tool.repostyle.banned-imports]\n"src/**" = ["tests", "httpx"]\n'


class TestCheckBannedImportByPath:
    @pytest.mark.parametrize(
        "source",
        [
            "import tests",
            "import tests.fakes",
            "from tests.unit import helpers",
            "import httpx",
        ],
        ids=["import", "import_submodule", "from_submodule", "second_source"],
    )
    def test_BannedSourceUnderGlob_FlagsViolation(
        self, tmp_path: Path, source: str
    ) -> None:
        target = _target(tmp_path, "src/pkg/m.py", source)
        violations = list(check_banned_import_by_path(target, source))
        assert len(violations) == 1
        assert violations[0].rule == RS_BANNED_IMPORT_BY_PATH

    @pytest.mark.parametrize(
        "source",
        ["import teststuff", "from testkit import helpers"],
        ids=["prefix_module", "prefix_from"],
    )
    def test_BannedPrefixButDistinctModule_NoViolation(
        self, tmp_path: Path, source: str
    ) -> None:
        target = _target(tmp_path, "src/pkg/m.py", source)
        assert list(check_banned_import_by_path(target, source)) == []

    @pytest.mark.parametrize(
        ("banned", "source"),
        [
            ("google.cloud.bigquery", "from google.cloud import bigquery"),
            ("google.cloud.bigquery", "from google.cloud import bigquery as bq"),
            ("google.cloud.bigquery", "from google.cloud import storage, bigquery"),
            ("google.cloud.bigquery", "from google.cloud.bigquery import Client"),
            ("google.cloud", "from google import cloud"),
            ("google.cloud", "from google.cloud import bigquery, storage"),
        ],
        ids=[
            "from_parent",
            "from_parent_alias",
            "from_parent_among_others",
            "from_banned_module",
            "from_grandparent",
            "banned_parent_reports_once",
        ],
    )
    def test_FromImportOfBannedModule_FlagsOneViolation(
        self, tmp_path: Path, banned: str, source: str
    ) -> None:
        target = _target(tmp_path, "src/pkg/m.py", source, table=_ban(banned))
        violations = list(check_banned_import_by_path(target, source))
        assert len(violations) == 1
        assert violations[0].rule == RS_BANNED_IMPORT_BY_PATH

    @pytest.mark.parametrize(
        "source",
        [
            "from google.cloud import storage",
            "from google.cloud import bigquery_storage",
            "from google import cloud",
            "from google.cloud import *",
        ],
        ids=["sibling", "prefix_sibling", "ancestor_package", "star"],
    )
    def test_FromImportBesideBannedModule_NoViolation(
        self, tmp_path: Path, source: str
    ) -> None:
        table = _ban("google.cloud.bigquery")
        target = _target(tmp_path, "src/pkg/m.py", source, table=table)
        assert list(check_banned_import_by_path(target, source)) == []

    def test_AllowedImportUnderGlob_NoViolation(self, tmp_path: Path) -> None:
        source = "import json\nfrom collections import OrderedDict\n"
        target = _target(tmp_path, "src/pkg/m.py", source)
        assert list(check_banned_import_by_path(target, source)) == []

    def test_BannedSourceOutsideGlob_NoViolation(self, tmp_path: Path) -> None:
        source = "import tests\n"
        target = _target(tmp_path, "scripts/m.py", source)
        assert list(check_banned_import_by_path(target, source)) == []

    def test_RelativeImport_NoViolation(self, tmp_path: Path) -> None:
        source = "from . import tests\n"
        target = _target(tmp_path, "src/pkg/m.py", source)
        assert list(check_banned_import_by_path(target, source)) == []

    def test_NoBannedImportsTable_NoViolation(self, tmp_path: Path) -> None:
        source = "import tests\n"
        target = _target(
            tmp_path, "src/pkg/m.py", source, table="[tool.other]\nx = 1\n"
        )
        assert list(check_banned_import_by_path(target, source)) == []

    @pytest.mark.parametrize(
        ("table", "match"),
        [
            ('[tool.repostyle.banned-imports]\n"*.py" = ["os", 42]\n', r"\*\.py"),
            ('[tool.repostyle.banned-imports]\n"src/**" = "os"\n', r"src/\*\*"),
            ('[tool.repostyle]\nbanned-imports = ["os"]\n', "banned-imports"),
        ],
        ids=["non_string_entry", "bare_string_entry", "non_table_setting"],
    )
    def test_MalformedBannedImports_RaisesValueError(
        self, tmp_path: Path, table: str, match: str
    ) -> None:
        source = "import os\n"
        target = _target(tmp_path, "src/pkg/m.py", source, table=table)
        with pytest.raises(ValueError, match=match):
            _ = list(check_banned_import_by_path(target, source))


def _ban(source: str) -> str:
    return f'[tool.repostyle.banned-imports]\n"src/**" = ["{source}"]\n'


def _target(
    tmp_path: Path, relative: str, source: str, table: str = _BANNED_TABLE
) -> Path:
    _ = (tmp_path / "pyproject.toml").write_text(table, encoding="utf-8")
    target = tmp_path / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    _ = target.write_text(source, encoding="utf-8")
    return target
