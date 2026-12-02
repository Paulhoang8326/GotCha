from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from ai.api import create_app
from ai.guardian import EphemeralStore


class SpyProvider:
    def __init__(self):
        self.calls = 0

    def complete(self, messages):
        self.calls += 1
        return {"timeline": [], "signals": [], "needs_more_context": False}


@pytest.fixture
def client():
    return TestClient(create_app(SpyProvider()))


def intent(client, *, recipient="shop-a"):
    response = client.post("/intent/confirm", json={
        "purpose": "Đặt cọc", "amount_vnd": 500000, "recipient": recipient,
    })
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    return response.json()["intent_id"]


def test_amount_mismatch(client):
    response = client.post("/payment/check", json={
        "intent_id": intent(client), "purpose": "Đặt cọc",
        "amount_vnd": 5000000, "recipient": "shop-a",
    })
    assert response.status_code == 200
    assert response.json() == {
        "status": "mismatch",
        "mismatches": [{"field": "amount_vnd", "expected": 500000, "actual": 5000000}],
        "recommended_action": "pause",
    }


def test_match_and_missing_context(client):
    key = intent(client)
    assert client.post("/payment/check", json={
        "intent_id": key, "purpose": " đặt  cọc ",
        "amount_vnd": 500000, "recipient": "SHOP-A",
    }).json()["status"] == "match"
    assert client.post("/payment/check", json={
        "intent_id": key, "amount_vnd": 500000,
    }).json()["status"] == "insufficient_context"
    assert client.post("/payment/check", json={
        "intent_id": key, "recipient": "shop-b",
    }).json()["status"] == "mismatch"


def test_distinct_recipients_are_not_collapsed_by_case_normalization(client):
    response = client.post("/payment/check", json={
        "intent_id": intent(client, recipient="shop-ß"),
        "amount_vnd": 500000, "purpose": "Đặt cọc", "recipient": "shop-ss",
    })
    assert response.status_code == 200
    assert response.json() == {
        "status": "mismatch",
        "mismatches": [{"field": "recipient", "expected": "shop-ß", "actual": "shop-ss"}],
        "recommended_action": "pause",
    }


@pytest.mark.parametrize("amount", [0, -1, True, "500000", 2.5])
def test_strict_amount_validation(client, amount):
    response = client.post("/intent/confirm", json={
        "purpose": "Đặt cọc", "amount_vnd": amount, "recipient": "shop-a",
    })
    assert response.status_code == 422


def test_unknown_intent(client):
    assert client.post("/payment/check", json={"intent_id": "unknown"}).status_code == 404


def test_expired_state():
    store = EphemeralStore(ttl_seconds=0)
    key = store.create({})
    with pytest.raises(HTTPException) as error:
        store.read(key)
    assert error.value.status_code == 404


def test_full_consent_allows_analysis_in_that_session():
    provider = SpyProvider()
    client = TestClient(create_app(provider))
    key = client.post("/sandbox/session").json()["session_id"]
    for participant, expected in (
        ("buyer", {"mode": "limited", "both_granted": False}),
        ("seller", {"mode": "full", "both_granted": True}),
    ):
        response = client.post("/sandbox/consent", json={
            "session_id": key, "participant": participant, "granted": True,
        })
        assert response.status_code == 200
        assert response.json() == expected

    response = client.post("/sandbox/analyze", json={
        "session_id": key, "transcript": "A: Xin xác minh.",
    })
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["risk_level"] == "no_indicators_found"
    assert provider.calls == 1


def test_limited_mode_denial_isolation_and_revocation_skip_provider(monkeypatch):
    load_provider = Mock(side_effect=AssertionError("Limited Mode must not resolve an AI provider"))
    monkeypatch.setattr("ai.api.get_analysis_provider", load_provider)
    client = TestClient(create_app())
    key = client.post("/sandbox/session").json()["session_id"]
    other = client.post("/sandbox/session").json()["session_id"]
    assert key != other
    body = {"session_id": key, "transcript": "A: Xin xác minh."}

    def assert_denied(session_id):
        response = client.post("/sandbox/analyze", json={**body, "session_id": session_id})
        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "consent_required"
        assert response.headers["cache-control"] == "no-store"
        assert body["transcript"] not in response.text

    assert_denied(key)
    for session_id, participant in ((key, "buyer"), (other, "seller")):
        response = client.post("/sandbox/consent", json={
            "session_id": session_id, "participant": participant, "granted": True,
        })
        assert response.status_code == 200
        assert response.json() == {"mode": "limited", "both_granted": False}
        assert_denied(session_id)

    response = client.post("/sandbox/consent", json={
        "session_id": key, "participant": "seller", "granted": True,
    })
    assert response.json() == {"mode": "full", "both_granted": True}
    assert_denied(other)

    response = client.post("/sandbox/consent", json={
        "session_id": key, "participant": "buyer", "granted": False,
    })
    assert response.status_code == 200
    assert response.json() == {"mode": "limited", "both_granted": False}
    assert_denied(key)

    response = client.post("/payment/check", json={
        "intent_id": intent(client), "amount_vnd": 5000000,
        "purpose": "Đặt cọc", "recipient": "shop-a",
    })
    assert response.status_code == 200
    assert response.json()["recommended_action"] == "pause"
    load_provider.assert_not_called()


def test_unknown_session_and_body_limit(client):
    assert client.post("/sandbox/analyze", json={
        "session_id": "unknown", "transcript": "A: Xin xác minh.",
    }).status_code == 404
    assert client.post("/intent/confirm", content=b" " * 17000).status_code == 413
