"""web_bot_auth checker — A8, iAR-parity.

Spec: `/.well-known/http-message-signatures-directory` returns a JSON document
declaring the site's accepted bot-signing keys/methods.
"""

from __future__ import annotations

import json

from aeo.audit.checkers import web_bot_auth
from tests.unit.audit.conftest import make_crawl


def test_valid_directory_pass() -> None:
    payload = json.dumps({"signatures": [{"key-id": "k1", "alg": "ed25519"}]})
    result = web_bot_auth.check(make_crawl(web_bot_auth_directory_content=payload))
    assert result.points_earned == 3.0
    assert result.status == "pass"
    assert result.findings == []


def test_missing_soft_warn() -> None:
    result = web_bot_auth.check(make_crawl(web_bot_auth_directory_content=None))
    assert result.points_earned == 0.0
    assert result.status == "warn"
    assert result.findings


def test_invalid_json_partial_credit_warn() -> None:
    result = web_bot_auth.check(make_crawl(web_bot_auth_directory_content="not json"))
    assert result.points_earned == 1.0
    assert result.status == "warn"
    assert any("parse" in f.message.lower() or "json" in f.message.lower() for f in result.findings)
