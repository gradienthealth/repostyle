from pathlib import Path

import pytest

from repostyle.rules import RS_FIELD_NAME_DIGEST, check_field_name_digest


class TestCheckFieldNameDigest:
    @pytest.mark.parametrize(
        ("source", "line"),
        [
            pytest.param(
                "import dataclasses\n"
                + "import hashlib\n"
                + "import json\n"
                + "def decision_id(action, change):\n"
                + "    content = json.dumps(\n"
                + "        [action, dataclasses.asdict(change)], sort_keys=True\n"
                + "    )\n"
                + "    return hashlib.sha256(content.encode()).hexdigest()\n",
                8,
                id="asdict-through-assigned-json",
            ),
            pytest.param(
                "from dataclasses import asdict\n"
                + "from hashlib import sha256\n"
                + "import json\n"
                + "def digest(facts):\n"
                + "    return sha256(json.dumps(asdict(facts)).encode()).hexdigest()\n",
                5,
                id="from-imports-inline",
            ),
            pytest.param(
                "import hashlib\n"
                + "import json\n"
                + "def digest(settings):\n"
                + "    values = vars(settings)\n"
                + "    values['uids'] = sorted(values['uids'])\n"
                + "    hasher = hashlib.new('sha256')\n"
                + "    hasher.update(json.dumps(values).encode())\n"
                + "    return hasher.hexdigest()\n",
                7,
                id="vars-into-hasher-update",
            ),
            pytest.param(
                "import hmac\n"
                + "import json\n"
                + "def sign(key, record):\n"
                + "    body = json.dumps(record.__dict__).encode()\n"
                + "    return hmac.new(key, body, 'sha256').hexdigest()\n",
                5,
                id="dunder-dict-into-hmac",
            ),
            pytest.param(
                "import hashlib\n"
                + "def fingerprint(settings):\n"
                + "    hasher = hashlib.sha256()\n"
                + "    for key, value in vars(settings).items():\n"
                + "        hasher.update(f'{key}={value}'.encode())\n"
                + "    return hasher.hexdigest()\n",
                5,
                id="for-items-into-update",
            ),
        ],
    )
    def test_DigestOverAttributeNames_IsFlagged(self, source: str, line: int) -> None:
        violations = list(check_field_name_digest(Path("ids.py"), source))

        assert [(v.rule, v.line) for v in violations] == [(RS_FIELD_NAME_DIGEST, line)]

    @pytest.mark.parametrize(
        "source",
        [
            pytest.param(
                "import hashlib\n"
                + "import json\n"
                + "def decision_id(action, change):\n"
                + "    content = json.dumps([action, change.site_code])\n"
                + "    return hashlib.sha256(content.encode()).hexdigest()\n",
                id="ordered-values",
            ),
            pytest.param(
                "import dataclasses\n"
                + "import hashlib\n"
                + "import json\n"
                + "def digest(facts):\n"
                + "    values = list(dataclasses.asdict(facts).values())\n"
                + "    return hashlib.sha256(json.dumps(values).encode()).hexdigest()\n",
                id="mapping-values",
            ),
            pytest.param(
                "import hashlib\n"
                + "def digest(record):\n"
                + "    return hashlib.sha256(vars(record)['uid'].encode()).hexdigest()\n",
                id="mapping-subscript",
            ),
            pytest.param(
                "import dataclasses\n"
                + "import json\n"
                + "def store(row, table):\n"
                + "    payload = json.dumps(dataclasses.asdict(row))\n"
                + "    table.update(payload)\n",
                id="update-on-non-digest",
            ),
            pytest.param(
                "import hashlib\n"
                + "import json\n"
                + "def request_hash(config):\n"
                + "    settings = config.model_dump(mode='json')\n"
                + "    return hashlib.sha256(json.dumps(settings).encode()).hexdigest()\n",
                id="pydantic-model-dump",
            ),
            pytest.param(
                "import dataclasses\n"
                + "import hashlib\n"
                + "def write(row):\n"
                + "    payload = dataclasses.asdict(row)\n"
                + "def digest(payload):\n"
                + "    return hashlib.sha256(payload).hexdigest()\n",
                id="name-from-another-function",
            ),
            pytest.param(
                "import hashlib\n"
                + "def asdict(row):\n"
                + "    return row\n"
                + "def digest(row):\n"
                + "    return hashlib.sha256(asdict(row)).hexdigest()\n",
                id="local-asdict",
            ),
        ],
    )
    def test_DigestOverValues_IsNotFlagged(self, source: str) -> None:
        assert list(check_field_name_digest(Path("ids.py"), source)) == []
