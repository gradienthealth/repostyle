from collections.abc import Callable
from pathlib import Path

import pytest

from repostyle.rules import (
    RS_MUTABLE_CONTAINER_EXPOSURE,
    check_mutable_container_exposure,
)

_WritePackage = Callable[[dict[str, str]], list[tuple[Path, str]]]


class TestMutableContainerScopedResolution:
    @pytest.mark.parametrize(
        ("source", "expected_symbol"),
        [
            pytest.param(
                "def local(Status) -> None:\n    pass\n\n"
                + "class Status:\n"
                + "    def labels(self) -> list[str]:\n"
                + "        return []\n",
                "'Status.labels'",
                id="sibling-param-sharing-class-name",
            ),
            pytest.param(
                "def local(list) -> None:\n    pass\n\n"
                + "def labels() -> list[str]:\n"
                + "    return []\n",
                "'labels'",
                id="sibling-param-shadowing-builtin",
            ),
            pytest.param(
                "class Store:\n"
                + "    def other(self, list: int) -> None:\n"
                + "        pass\n\n"
                + "    def items(self) -> list[str]:\n"
                + "        return []\n",
                "'Store.items'",
                id="sibling-method-param-shadowing-builtin",
            ),
            pytest.param(
                "def local(object) -> None:\n    pass\n\n"
                + "class Service(object):\n"
                + "    def items(self) -> list[str]:\n"
                + "        return []\n",
                "'Service.items'",
                id="sibling-param-shadowing-object-base",
            ),
            pytest.param(
                "def override(fn):\n    return fn\n\n"
                + "class Service:\n"
                + "    @override\n"
                + "    def items(self) -> list[str]:\n"
                + "        return []\n",
                "'Service.items'",
                id="local-override-decorator-not-exempt",
            ),
            pytest.param(
                "from thirdparty import override\n\n"
                + "class Service:\n"
                + "    @override\n"
                + "    def items(self) -> list[str]:\n"
                + "        return []\n",
                "'Service.items'",
                id="thirdparty-override-decorator-not-exempt",
            ),
            pytest.param(
                "from typing import override\n\n"
                + "def override(fn):\n    return fn\n\n"
                + "class Service:\n"
                + "    @override\n"
                + "    def items(self) -> list[str]:\n"
                + "        return []\n",
                "'Service.items'",
                id="rebound-typing-override-not-exempt",
            ),
        ],
    )
    def test_UnrelatedShadowingAndUnverifiedOverride_StillFlag(
        self, write_package: _WritePackage, source: str, expected_symbol: str
    ) -> None:
        files = write_package({"api.py": source})

        findings = list(check_mutable_container_exposure(files))

        assert len(findings) == 1
        assert findings[0][1].rule == RS_MUTABLE_CONTAINER_EXPOSURE
        assert expected_symbol in findings[0][1].message
