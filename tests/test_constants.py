import sys
from pathlib import Path

import pytest

from repostyle.rules import RS_FINAL_CONSTANT, check_final_constant

_PY = Path("src/pkg/mod.py")
_REQUIRES_PEP695 = pytest.mark.skipif(
    sys.version_info < (3, 12), reason="PEP 695 syntax requires Python 3.12+"
)


class TestCheckFinalConstantFlags:
    @pytest.mark.parametrize(
        "source",
        [
            pytest.param("LIMIT = 3\n", id="unannotated-int"),
            pytest.param('X = "Foo"\n', id="unannotated-string-stays-flagged"),
            pytest.param("LIMIT: int = 3\n", id="annotated-int"),
            pytest.param("X = 1\n", id="single-letter-uppercase"),
            pytest.param("MAX_RETRY_2 = 5\n", id="digits-and-underscores"),
            pytest.param("DEFAULT = None\n", id="bare-none-value"),
            pytest.param(
                "EXCEPTIONS = (ValueError, TypeError)\n", id="tuple-of-classes"
            ),
            pytest.param("MASK = 1 | 2\n", id="int-bitor"),
            pytest.param(
                "ALL_IDS = frozenset(A) | frozenset(B)\n", id="frozenset-bitor"
            ),
            pytest.param("TOTAL = 60 * 60\n", id="arithmetic-on-literals"),
            pytest.param("SLICE = ITEMS[1:3]\n", id="slice-expression"),
            pytest.param(
                '_DATA = {"a": 1}\nVAL = _DATA["a"]\n', id="subscript-of-local-literal"
            ),
            pytest.param(
                "MODE: Severity = Severity.WARNING\n", id="annotated-enum-member"
            ),
            pytest.param("_DEFAULT = 3\nLIMIT = _DEFAULT\n", id="local-literal-alias"),
            pytest.param(
                "from custom import Final\nLIMIT: Final = 3\n",
                id="non-typing-final-import",
            ),
            pytest.param(
                "from typing import Final\nFinal = object\nLIMIT: Final = 3\n",
                id="shadowed-final-import",
            ),
            pytest.param("LIMIT = 3  # type: int\n", id="type-comment-still-flagged"),
            pytest.param(
                "LIMIT = 3\ndef f():\n    LIMIT = 4\n", id="unrelated-function-local"
            ),
            pytest.param(
                "LIMIT = 3\nclass C:\n    LIMIT = 4\n", id="unrelated-class-attr"
            ),
            pytest.param(
                "LIMIT = 3\n_vals = [LIMIT for LIMIT in range(3)]\n",
                id="unrelated-comprehension-target",
            ),
            pytest.param(
                "LIMIT = 3\ndef f():\n    global LIMIT\n    return LIMIT\n",
                id="global-read-only-in-function",
            ),
            pytest.param(
                "LIMIT = 3\ndef outer():\n    global LIMIT\n"
                + "    def inner():\n        LIMIT = 4\n",
                id="inner-local-does-not-inherit-global",
            ),
        ],
    )
    def test_EligiblePublicConstant_FlagsViolation(self, source: str) -> None:
        violations = list(check_final_constant(_PY, source))
        assert len(violations) == 1
        assert violations[0].rule == RS_FINAL_CONSTANT

    def test_TestModulePublicConstant_AlsoChecked(self) -> None:
        violations = list(check_final_constant(Path("tests/test_x.py"), "LIMIT = 3\n"))
        assert len(violations) == 1
        assert violations[0].rule == RS_FINAL_CONSTANT

    def test_NonPythonFile_NotChecked(self) -> None:
        assert list(check_final_constant(Path("README.md"), "LIMIT = 3\n")) == []


class TestCheckFinalConstantRecognizedForms:
    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "from typing import Final\nLIMIT: Final = 3\n", id="typing-bare"
            ),
            pytest.param(
                "from typing import Final\nLIMIT: Final[int] = 3\n",
                id="typing-subscripted",
            ),
            pytest.param(
                "from typing_extensions import Final\nLIMIT: Final = 3\n",
                id="typing-extensions-bare",
            ),
            pytest.param(
                "from typing_extensions import Final\nLIMIT: Final[int] = 3\n",
                id="typing-extensions-subscripted",
            ),
            pytest.param(
                "from typing import Final as F\nLIMIT: F = 3\n", id="aliased-bare"
            ),
            pytest.param(
                "from typing import Final as F\nLIMIT: F[int] = 3\n",
                id="aliased-subscripted",
            ),
            pytest.param(
                "from typing_extensions import Final as F\nLIMIT: F[int] = 3\n",
                id="typing-extensions-aliased",
            ),
            pytest.param(
                "import typing\nLIMIT: typing.Final = 3\n", id="qualified-bare"
            ),
            pytest.param(
                "import typing\nLIMIT: typing.Final[int] = 3\n",
                id="qualified-subscripted",
            ),
            pytest.param(
                "import typing as t\nLIMIT: t.Final[int] = 3\n", id="qualified-aliased"
            ),
            pytest.param(
                "import typing_extensions as te\nLIMIT: te.Final[int] = 3\n",
                id="qualified-typing-extensions",
            ),
            pytest.param(
                'from typing import Final\nLIMIT: "Final" = 3\n', id="quoted-bare"
            ),
            pytest.param(
                'from typing import Final\nLIMIT: "Final[int]" = 3\n',
                id="quoted-subscripted",
            ),
            pytest.param(
                'import typing as t\nLIMIT: "t.Final[int]" = 3\n', id="quoted-qualified"
            ),
            pytest.param(
                'from typing import Final as F\nLIMIT: "F[int]" = 3\n',
                id="quoted-aliased",
            ),
            pytest.param(
                "from __future__ import annotations\n"
                + "from typing import TYPE_CHECKING\n"
                + "if TYPE_CHECKING:\n    from typing import Final\n"
                + "LIMIT: Final = 3\n",
                id="type-checking-final-recognized",
            ),
            pytest.param(
                "try:\n    from typing import Final\n"
                + "except ImportError:\n    from typing_extensions import Final\n"
                + "LIMIT: Final = 3\n",
                id="try-except-fallback-final",
            ),
            pytest.param(
                "from typing import Final\nLIMIT: Final = 3\ndef f():\n    Final = 1\n",
                id="function-local-does-not-shadow-final",
            ),
        ],
    )
    def test_FinalAnnotatedConstant_NoViolation(self, source: str) -> None:
        assert list(check_final_constant(_PY, source)) == []


class TestCheckFinalConstantExemptions:
    @pytest.mark.parametrize(
        "source",
        [
            pytest.param("_LIMIT = 3\n", id="private-constant"),
            pytest.param("limit = 3\n", id="lowercase-name"),
            pytest.param("Limit = 3\n", id="capwords-name"),
            pytest.param("class C:\n    LIMIT = 3\n", id="class-body"),
            pytest.param(
                "from dataclasses import dataclass\n"
                + "@dataclass\nclass C:\n    LIMIT: int = 3\n",
                id="dataclass-field",
            ),
            pytest.param(
                "import enum\nclass Color(enum.Enum):\n    RED = 1\n", id="enum-member"
            ),
            pytest.param("if True:\n    LIMIT = 3\n", id="nested-in-if"),
            pytest.param(
                "if TYPE_CHECKING:\n    LIMIT = 3\n", id="nested-in-type-checking"
            ),
            pytest.param(
                "try:\n    LIMIT = 3\nexcept Exception:\n    pass\n",
                id="nested-in-try",
            ),
            pytest.param("for _ in range(1):\n    LIMIT = 3\n", id="nested-in-for"),
            pytest.param("while False:\n    LIMIT = 3\n", id="nested-in-while"),
            pytest.param(
                "match x:\n    case 1:\n        LIMIT = 3\n", id="nested-in-match"
            ),
            pytest.param("A = B = 1\n", id="chained-assignment"),
            pytest.param("A, B = 1, 2\n", id="tuple-unpacking"),
            pytest.param("[A, *B] = items\n", id="list-starred-unpacking"),
            pytest.param("LIMIT: int\n", id="annotation-only"),
        ],
    )
    def test_SyntacticAndStructuralExemption_NoViolation(self, source: str) -> None:
        assert list(check_final_constant(_PY, source)) == []

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param("LIMIT = 3\nLIMIT = 4\n", id="second-assignment"),
            pytest.param(
                "LIMIT = 3\nif flag:\n    LIMIT = 4\n", id="conditional-rebind"
            ),
            pytest.param("LIMIT = 3\nLIMIT += 1\n", id="augmented-assign"),
            pytest.param("LIMIT = 3\ndel LIMIT\n", id="del-statement"),
            pytest.param(
                "LIMIT = 3\nif x:\n    from backend import LIMIT\n",
                id="conditional-import-rebind",
            ),
            pytest.param(
                "LIMIT = 3\ntry:\n    from backend import X as LIMIT\n"
                + "except ImportError:\n    pass\n",
                id="try-import-alias-rebind",
            ),
            pytest.param(
                "LIMIT = 3\nfor LIMIT in range(3):\n    pass\n", id="for-target"
            ),
            pytest.param(
                "LIMIT = 3\nwith ctx() as LIMIT:\n    pass\n", id="with-target"
            ),
            pytest.param(
                "LIMIT = 3\nmatch val:\n    case LIMIT:\n        pass\n",
                id="match-as-target",
            ),
            pytest.param(
                "LIMIT = 3\nmatch val:\n    case [*LIMIT]:\n        pass\n",
                id="match-star-target",
            ),
            pytest.param(
                "LIMIT = 3\nmatch val:\n    case {**LIMIT}:\n        pass\n",
                id="match-mapping-rest",
            ),
            pytest.param(
                "LIMIT = 3\nif (LIMIT := fetch()):\n    pass\n", id="walrus-module"
            ),
            pytest.param(
                "LIMIT = 3\n_x = [(LIMIT := i) for i in range(2)]\n",
                id="walrus-in-comprehension",
            ),
            pytest.param(
                "LIMIT = 3\ndef reset():\n    global LIMIT\n    LIMIT = 0\n",
                id="global-write-in-function",
            ),
            pytest.param(
                "LIMIT = 3\ndef bump():\n    global LIMIT\n    LIMIT += 1\n",
                id="global-augassign-in-function",
            ),
            pytest.param(
                "LIMIT = 3\ndef drop():\n    global LIMIT\n    del LIMIT\n",
                id="global-del-in-function",
            ),
            pytest.param(
                "LIMIT = 3\nclass C:\n    def reset(self):\n"
                + "        global LIMIT\n        LIMIT = 0\n",
                id="global-write-in-method",
            ),
            pytest.param(
                "DEFAULT_BUFFER_SIZE = 1\nfrom io import *\n",
                id="wildcard-import-top-level",
            ),
            pytest.param(
                "if cond:\n    from io import *\nDEFAULT_BUFFER_SIZE = 1\n",
                id="wildcard-import-conditional",
            ),
        ],
    )
    def test_MultipleBindings_NoViolation(self, source: str) -> None:
        assert list(check_final_constant(_PY, source)) == []

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "type IDS = list[int]\n", id="pep695-type", marks=_REQUIRES_PEP695
            ),
            pytest.param(
                "from typing import TypeAlias\nIDS: TypeAlias = list[int]\n",
                id="explicit-type-alias",
            ),
            pytest.param(
                "import typing\nIDS: typing.TypeAlias = int\n",
                id="qualified-type-alias",
            ),
            pytest.param(
                "from typing import TypeAlias as TA\nIDS: TA = int\n",
                id="aliased-type-alias",
            ),
            pytest.param(
                'from typing import TypeAlias\nIDS: "TypeAlias" = int\n',
                id="quoted-type-alias",
            ),
            pytest.param("IDS = list[int]\n", id="implicit-generic-alias"),
            pytest.param("X = int | None\n", id="implicit-union-none"),
            pytest.param("X = int | str\n", id="implicit-union-builtins"),
            pytest.param(
                "from typing import Any\nJSON = dict[str, Any]\n",
                id="implicit-dict-any",
            ),
            pytest.param("ALIAS = MyModel\n", id="ambiguous-capwords-name"),
            pytest.param("ALIAS = pkg.MyModel\n", id="ambiguous-capwords-attr"),
            pytest.param("from uuid import UUID\nID = UUID\n", id="imported-uuid-type"),
            pytest.param(
                "from datetime import date\nDATE = date\n", id="imported-date-type"
            ),
            pytest.param(
                "import datetime\nDATE = datetime.date\n", id="dotted-date-type"
            ),
            pytest.param(
                "_T = make_type()\nALIAS = _T\n", id="non-literal-module-binding"
            ),
            pytest.param(
                "import re\nFLAGS = re.IGNORECASE | re.MULTILINE\n",
                id="ambiguous-attr-bitor",
            ),
            pytest.param("MODE = Severity.WARNING\n", id="bare-attribute-value"),
            pytest.param("RAW = int\n", id="builtin-type-alias"),
            pytest.param(
                "_Inner = dict[str, int]\nOUTER = _Inner | None\n",
                id="chained-implicit-alias",
            ),
            pytest.param(
                'from typing import TypeVar\nT = TypeVar("T")\n', id="typevar"
            ),
            pytest.param(
                'from typing import ParamSpec\nP = ParamSpec("P")\n', id="paramspec"
            ),
            pytest.param(
                'from typing import TypeVarTuple\nTS = TypeVarTuple("TS")\n',
                id="typevartuple",
            ),
            pytest.param(
                'from typing import NewType\nUSER_ID = NewType("USER_ID", int)\n',
                id="newtype",
            ),
            pytest.param(
                "from typing_extensions import TypeAliasType\n"
                + 'ALIAS = TypeAliasType("ALIAS", int)\n',
                id="typealiastype",
            ),
            pytest.param(
                'from typing import TypedDict\nROW = TypedDict("ROW", {"a": int})\n',
                id="functional-typeddict",
            ),
            pytest.param(
                'from typing import NamedTuple\nPAIR = NamedTuple("PAIR", [("a", int)])\n',
                id="functional-namedtuple",
            ),
            pytest.param(
                'from typing import TypeVar as TV\nT = TV("T")\n',
                id="aliased-factory",
            ),
            pytest.param(
                'import typing\nUSER_ID = typing.NewType("USER_ID", int)\n',
                id="qualified-factory",
            ),
            pytest.param(
                "from factories import NewType, TypeVar\n"
                + 'ID = NewType("ID", int)\nT = TypeVar("T")\n',
                id="reexported-typing-factories",
            ),
            pytest.param("X = type(obj)\n", id="type-call"),
            pytest.param(
                'from enum import Enum\nCOLOR = Enum("COLOR", ["RED"])\n',
                id="functional-enum",
            ),
            pytest.param(
                'import enum\nCOLOR = enum.Enum("COLOR", ["RED"])\n',
                id="qualified-functional-enum",
            ),
            pytest.param(
                'CODE = IntEnum("CODE", ["A"])\n'
                + 'STATUS = StrEnum("STATUS", ["OK"])\n'
                + 'BITS = Flag("BITS", ["R"])\n'
                + 'MASK = IntFlag("MASK", ["R"])\n',
                id="enum-subclass-factories",
            ),
            pytest.param(
                'X = NewType("A", int) | str\nY = type(obj) | None\n',
                id="type-producing-call-in-union",
            ),
        ],
    )
    def test_TypeDeclaration_NoViolation(self, source: str) -> None:
        assert list(check_final_constant(_PY, source)) == []
