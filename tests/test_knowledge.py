from hashlib import sha256
from fastapi.testclient import TestClient

from ai.api import create_app
from ai.knowledge import minimize_messages, retrieve_patterns
from ai.schemas import Message


class ContextSpy:
    def __init__(self):
        self.calls = []

    def complete(self, messages):
        self.calls.append((messages, ""))
        return {"timeline": [], "signals": [], "needs_more_context": False}

    def complete_with_context(self, messages, context):
        self.calls.append((messages, context))
        return {"timeline": [{"phase": "payment_request", "description": "Yêu cầu đặt cọc", "action_status": "requested", "message_ids": ["m1"]}], "signals": [], "needs_more_context": False}


def test_retrieval_matches_vietnamese_and_has_curated_sources():
    results = retrieve_patterns([Message(id="m1", text="Chuyen coc ngay, chi con 5 phut giu hang.")])
    ids = {p.pattern_id for p in results}
    assert {"shopping_deposit", "time_pressure"} <= ids
    assert all(p.source_url.startswith("https://") for p in results)


def test_no_match():
    assert retrieve_patterns([Message(id="m1", text="Hôm nay trời đẹp.")]) == []


def test_minimization():
    messages = minimize_messages([Message(id="m1", text="Email: alice@example.com, OTP: 654321, số điện thoại 0912345678", speaker="Alice", timestamp="2026-01-01")])
    msg = messages[0]
    assert msg.id == "m1" and msg.speaker is None and msg.timestamp is None
    assert all(value not in msg.text for value in ("alice@example.com", "654321", "0912345678"))
    assert "OTP" in msg.text
    assert "500.000" in minimize_messages([Message(id="m1", text="Đặt cọc 500.000 đồng")])[0].text


def test_both_entry_points_share_curated_context_and_redaction():
    provider = ContextSpy()
    client = TestClient(create_app(provider))
    text = "Đặt cọc ngay, chỉ còn 5 phút. Email: alice@example.com"
    result = client.post("/analyze", json={"transcript": text})
    assert result.status_code == 200
    body = result.json()
    assert body["similar_patterns"]
    assert provider.calls[0][1]
    assert "alice@example.com" not in provider.calls[0][0][0].text
    assert "alice@example.com" not in body["timeline"][0]["evidence"][0]["quote"]
    session = client.post("/sandbox/session", json={"scope_digest": sha256(text.encode()).hexdigest()}).json()
    request = {"session_id": session["session_id"], "role_token": session["buyer_token"], "transcript": text}
    assert client.post("/sandbox/analyze", json=request).status_code == 403
    assert len(provider.calls) == 1
    for participant in ("buyer", "seller"):
        assert client.post("/sandbox/consent", json={"session_id": session["session_id"], "role_token": session[participant + "_token"], "participant": participant, "granted": True}).status_code == 200
    protected = client.post("/sandbox/analyze", json=request)
    assert protected.status_code == 200
    assert protected.json()["similar_patterns"] == body["similar_patterns"]
    assert len(provider.calls) == 2
