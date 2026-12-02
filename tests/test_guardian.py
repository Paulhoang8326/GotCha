from hashlib import sha256
from concurrent.futures import ThreadPoolExecutor
from threading import Event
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


def new_session(client):
    digest = sha256("A: Xin xác minh.".encode()).hexdigest()
    response = client.post("/sandbox/session", json={"scope_digest": digest})
    assert response.status_code == 200
    return response.json()


def access(session, participant="buyer"):
    return {"session_id": session["session_id"], "role_token": session[participant + "_token"]}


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
    key = new_session(client)
    for participant, expected in (
        ("buyer", {"mode": "limited", "both_granted": False}),
        ("seller", {"mode": "full", "both_granted": True}),
    ):
        response = client.post("/sandbox/consent", json={
            **access(key, participant), "participant": participant, "granted": True,
        })
        assert response.status_code == 200
        assert response.json() == expected

    response = client.post("/sandbox/analyze", json={
        **access(key), "transcript": "A: Xin xác minh.",
    })
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["risk_level"] == "no_indicators_found"
    assert provider.calls == 1


def test_limited_mode_denial_isolation_and_revocation_skip_provider(monkeypatch):
    load_provider = Mock(side_effect=AssertionError("Limited Mode must not resolve an AI provider"))
    monkeypatch.setattr("ai.api.get_analysis_provider", load_provider)
    client = TestClient(create_app())
    key = new_session(client)
    other = new_session(client)
    assert key != other
    body = {**access(key), "transcript": "A: Xin xác minh."}

    def assert_denied(session_id):
        response = client.post("/sandbox/analyze", json={**body, **access(session_id)})
        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "consent_required"
        assert response.headers["cache-control"] == "no-store"
        assert body["transcript"] not in response.text

    assert_denied(key)
    for session_id, participant in ((key, "buyer"), (other, "seller")):
        response = client.post("/sandbox/consent", json={
            **access(session_id, participant), "participant": participant, "granted": True,
        })
        assert response.status_code == 200
        assert response.json() == {"mode": "limited", "both_granted": False}
        assert_denied(session_id)

    response = client.post("/sandbox/consent", json={
        **access(key, "seller"), "participant": "seller", "granted": True,
    })
    assert response.json() == {"mode": "full", "both_granted": True}
    assert_denied(other)

    response = client.post("/sandbox/consent", json={
        **access(key, "buyer"), "participant": "buyer", "granted": False,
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


@pytest.mark.parametrize("regrant", [False, True])
def test_revoking_consent_discards_in_progress_analysis(monkeypatch, regrant):
    started, release = Event(), Event()
    provider = SpyProvider()
    original_complete = provider.complete

    def complete(messages):
        started.set()
        assert release.wait(timeout=5), "The test must release the model response"
        return original_complete(messages)

    monkeypatch.setattr(provider, "complete", complete)
    app = create_app(provider)
    client = TestClient(app)
    session_id = new_session(client)

    def consent(participant, granted):
        response = client.post("/sandbox/consent", json={
            **access(session_id, participant), "participant": participant, "granted": granted,
        })
        assert response.is_success
        return response.json()["both_granted"]

    assert not consent("buyer", True)
    assert consent("seller", True)
    request = {**access(session_id), "transcript": "A: Xin xác minh."}

    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(TestClient(app).post, "/sandbox/analyze", json=request)
        try:
            assert started.wait(timeout=5), "The model call must start before revocation"
            assert not consent("seller", False)
            if regrant:
                assert consent("seller", True)
        finally:
            release.set()
        response = pending.result(timeout=5)

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "consent_required"
    assert provider.calls == 1
    if regrant:
        assert client.post("/sandbox/analyze", json=request).status_code == 200


def test_unknown_session_and_body_limit(client):
    assert client.post("/sandbox/analyze", json={
        "session_id": "unknown", "role_token": "unknown", "transcript": "A: Xin xác minh.",
    }).status_code == 404
    assert client.post("/intent/confirm", content=b" " * 17000).status_code == 413

def test_role_scope_and_reset(client):
    session = new_session(client)
    for role in ("buyer", "seller"):
        assert client.post("/sandbox/consent", json={**access(session, role), "participant": role, "granted": True}).is_success
    body = {"transcript": "A: Xin xác minh."}
    for credential in (access(session, "seller"), access(new_session(client)) | {"session_id": session["session_id"]}):
        assert client.post("/sandbox/analyze", json={**credential, **body}).json()["detail"]["code"] == "access_denied"
    assert client.post("/sandbox/analyze", json={**access(session), "transcript": "Khác"}).json()["detail"]["code"] == "scope_changed"
    assert client.post("/sandbox/reset", json=access(session, "seller")).status_code == 403
    assert client.post("/sandbox/reset", json=access(session)).status_code == 200
    assert client.post("/sandbox/analyze", json={**access(session), **body}).status_code == 404


def test_analysis_quota_keeps_payment_available(client):
    for _ in range(12):
        assert client.post("/analyze", json={"transcript": "Xin chào"}).status_code == 200
    response = client.post("/analyze", json={"transcript": "Xin chào"})
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0
    assert intent(client)
