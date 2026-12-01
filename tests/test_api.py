import base64
from collections.abc import Sequence

import pytest
from fastapi.testclient import TestClient

from ai.api import create_app
from ai.provider import ModelOutputError, ProviderError
from ai.schemas import Message


class FixedProvider:
    def __init__(self, reply: object) -> None:
        self.reply = reply
        self.messages: list[Message] = []

    def complete(self, messages: Sequence[Message]) -> object:
        self.messages = list(messages)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def prediction(*kinds: str, message_id: str = "m2") -> dict:
    return {
        "timeline": [],
        "signals": [
            {"kind": kind, "explanation": "Dấu hiệu được ghi nhận.", "message_ids": [message_id]}
            for kind in kinds
        ],
        "needs_more_context": False,
    }


def test_analyze_transcript_returns_source_evidence_and_safe_steps() -> None:
    provider = FixedProvider(prediction("payment_request", "recipient_change"))
    client = TestClient(create_app(provider))
    line = "B: Người nhận tiền trong yêu cầu mới đã thay đổi."
    response = client.post("/analyze", json={"transcript": f"A: Chi phí đã được thống nhất.\n\n{line}"})

    assert response.status_code == 200
    assert [message.id for message in provider.messages] == ["m1", "m2"]
    result = response.json()
    assert result["risk_level"] == "pause"
    assert result["signals"][0]["evidence"] == [{"message_id": "m2", "quote": line}]
    assert result["recommendations"][0]["code"] == "pause_payment"


def test_normal_payment_request_does_not_raise_a_warning() -> None:
    client = TestClient(create_app(FixedProvider(prediction("payment_request"))))
    response = client.post("/analyze", json={
        "messages": [{"id": "m2", "text": "Đây là yêu cầu thanh toán đã thống nhất."}],
    })

    assert response.status_code == 200
    assert response.json()["risk_level"] == "no_indicators_found"


def test_unavailable_evidence_does_not_trigger_a_high_risk_warning() -> None:
    client = TestClient(create_app(FixedProvider(prediction("otp_request", message_id="future"))))
    response = client.post("/analyze", json={"transcript": "Đây là đoạn trao đổi ngắn."})

    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "insufficient_context"
    assert result["risk_level"] == "insufficient_context"
    assert result["signals"] == []


@pytest.mark.parametrize("body", [
    {"transcript": " \n "},
    {"messages": [{"id": "x", "text": "Một."}, {"id": "x", "text": "Hai."}]},
    {"transcript": "Nội dung riêng.", "messages": []},
])
def test_invalid_input_is_rejected_without_echoing_conversation(body: dict) -> None:
    response = TestClient(create_app(FixedProvider({}))).post("/analyze", json=body)

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_input"
    assert "Nội dung riêng" not in response.text


@pytest.mark.parametrize(("error", "expected_status", "expected_code"), [
    (ProviderError("provider details"), 503, "analysis_unavailable"),
    (ModelOutputError("provider details"), 502, "invalid_model_output"),
])
def test_provider_failures_are_not_returned_as_risk_results(
    error: Exception, expected_status: int, expected_code: str,
) -> None:
    client = TestClient(create_app(FixedProvider(error)))
    response = client.post("/analyze", json={"transcript": "Đoạn trao đổi mẫu."})

    assert response.status_code == expected_status
    assert response.json()["detail"]["code"] == expected_code
    assert "provider details" not in response.text


def test_missing_provider_configuration_keeps_health_available(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GEMINI_API_KEY", "GEMINI_MODEL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    client = TestClient(create_app())

    assert client.get("/health").json() == {"status": "ok"}
    response = client.post("/analyze", json={"transcript": "Nội dung giả lập."})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "analysis_unavailable"


def test_uploaded_text_is_prepared_for_review_before_analysis() -> None:
    provider = FixedProvider(prediction("payment_request"))
    client = TestClient(create_app(provider))
    chat = "A: Mình đã xem hóa đơn.\nB: Đây là khoản đã xác nhận."
    response = client.post("/transcribe", json={"files": [
        {"name": "conversation.TXT", "data": base64.b64encode(chat.encode()).decode()},
    ]})

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"transcript": chat}
    assert provider.messages == []

    analysis = client.post("/analyze", json=response.json())
    assert analysis.status_code == 200
    assert [message.text for message in provider.messages] == chat.splitlines()


def test_invalid_upload_produces_safe_error() -> None:
    response = TestClient(create_app()).post("/transcribe", json={"files": [
        {"name": "notes.jpg", "data": base64.b64encode(b"private content").decode()},
    ]})

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_file"
    assert "private content" not in response.text


def test_http_body_limit_covers_requests_without_content_length() -> None:
    def chunks():
        for _ in range(9):
            yield b" " * (64 * 1024)

    response = TestClient(create_app()).post(
        "/analyze", content=chunks(), headers={"content-type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "input_too_large"
