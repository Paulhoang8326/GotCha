from fastapi.testclient import TestClient
import pytest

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


def intent(client):
    response = client.post("/intent/confirm", json={
        "purpose": "Đặt cọc", "amount_vnd": 500000, "recipient": "shop-a",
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
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        store.read(key)
    assert error.value.status_code == 404


def test_consent_and_revocation():
    provider = SpyProvider()
    client = TestClient(create_app(provider))
    key = client.post("/sandbox/session").json()["session_id"]
    other = client.post("/sandbox/session").json()["session_id"]
    body = {"session_id": key, "transcript": "A: Xin xác minh."}
    assert client.post("/sandbox/analyze", json=body).status_code == 403
    assert provider.calls == 0
    for participant in ("buyer", "seller"):
        result = client.post("/sandbox/consent", json={
            "session_id": key, "participant": participant, "granted": True,
        })
        assert result.status_code == 200
        assert result.json()["both_granted"] == (participant == "seller")
    assert client.post("/sandbox/analyze", json={**body, "session_id": other}).status_code == 403
    assert provider.calls == 0
    assert client.post("/sandbox/analyze", json=body).status_code == 200
    assert provider.calls == 1
    client.post("/sandbox/consent", json={
        "session_id": key, "participant": "buyer", "granted": False,
    })
    assert client.post("/sandbox/analyze", json=body).status_code == 403
    assert provider.calls == 1
    assert client.post("/payment/check", json={"intent_id": intent(client)}).status_code == 200


def test_unknown_session_and_body_limit(client):
    assert client.post("/sandbox/analyze", json={
        "session_id": "unknown", "transcript": "A: Xin xác minh.",
    }).status_code == 404
    assert client.post("/intent/confirm", content=b" " * 17000).status_code == 413
