import io
import json
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest

from ai import gemini
from ai.agent import ModelFollowUp
from ai.gemini import GeminiProvider, MediaPart
from ai.pipeline import analyze_messages
from ai.provider import ModelOutputError, ModelRefusalError, ProviderConfigurationError, ProviderError
from ai.schemas import Message, RawAnalysis


@pytest.fixture
def provider():
    return GeminiProvider(api_key="test-key", model="models/test-model")


def mock_gemini_response(monkeypatch, envelope):
    open_request = Mock(return_value=io.BytesIO(json.dumps(envelope).encode("utf-8")))
    monkeypatch.setattr(gemini._OPENER, "open", open_request)
    return open_request


def completion(output):
    return {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(output)}]}}]}


def test_native_request_uses_shared_schema_and_production_evidence_validation(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    provider = GeminiProvider.from_env()
    message = Message(id="m1", text="Mình sẽ kiểm tra trước khi quyết định.", speaker="Bạn")
    output = {
        "timeline": [{"phase": "verification", "description": "Người dùng muốn xác minh.",
                      "action_status": "reported", "message_ids": ["m1"]}],
        "signals": [],
        "needs_more_context": False,
    }
    open_request = mock_gemini_response(monkeypatch, completion(output))

    result = analyze_messages([message], provider)

    request = open_request.call_args.args[0]
    payload = json.loads(request.data)
    assert request.full_url == "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent"
    assert request.get_method() == "POST"
    assert dict((name.lower(), value) for name, value in request.header_items()) == {
        "x-goog-api-key": "test-key", "content-type": "application/json"
    }
    assert open_request.call_args.kwargs["timeout"] > 0
    assert payload["systemInstruction"]["parts"][0]["text"]
    assert "tools" not in payload
    assert payload["generationConfig"] == {
        "responseMimeType": "application/json", "responseJsonSchema": RawAnalysis.model_json_schema()
    }
    assert json.loads(payload["contents"][0]["parts"][0]["text"]) == {
        "messages": [{"id": "m1", "text": message.text, "speaker": "Bạn"}]
    }
    assert result.timeline[0].evidence[0].quote == message.text


def test_native_transcription_passes_media_in_order_and_preserves_text(provider, monkeypatch):
    transcript = "Bạn: Mình sẽ xem lại.\nMình: [không đọc được]\n"
    open_request = mock_gemini_response(monkeypatch, completion({"transcript": transcript}))

    assert provider.transcribe([MediaPart("image/png", "QQ=="), MediaPart("image/jpeg", "Qg==")]) == transcript

    payload = json.loads(open_request.call_args.args[0].data)
    assert payload["contents"][0]["parts"] == [
        {"inlineData": {"mimeType": "image/png", "data": "QQ=="}},
        {"inlineData": {"mimeType": "image/jpeg", "data": "Qg=="}},
    ]
    assert payload["generationConfig"]["responseJsonSchema"]["required"] == ["transcript"]
    assert "chép" in payload["systemInstruction"]["parts"][0]["text"].lower()
    assert "tools" not in payload


def test_native_follow_up_keeps_case_data_separate_and_requests_the_guidance_schema(provider, monkeypatch):
    guidance = {"answer": "Gọi số đã biết trước.", "draft_reply": "", "missing_information": [], "message_ids": ["m1"]}
    open_request = mock_gemini_response(monkeypatch, completion(guidance))
    schema = ModelFollowUp.model_json_schema()
    case = {"messages": [{"id": "m1", "text": "Chuyển gấp."}], "history": [], "action": "verify"}

    assert provider.complete_follow_up("Use only the case.", case, schema) == guidance
    body = json.loads(open_request.call_args.args[0].data)
    assert body["systemInstruction"]["parts"][0]["text"] == "Use only the case."
    assert json.loads(body["contents"][0]["parts"][0]["text"]) == case
    assert body["generationConfig"]["responseJsonSchema"] == schema
    assert "tools" not in body


def test_native_response_ignores_thought_parts_and_combines_text(monkeypatch, provider):
    mock_gemini_response(monkeypatch, {
        "candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"thought": True, "text": "private reasoning"},
            {"text": '{"transcript":'},
            {"text": '"Mình đến rồi."}'},
        ]}}]
    })

    assert provider.transcribe([MediaPart("application/pdf", "QQ==")]) == "Mình đến rồi."


@pytest.mark.parametrize(("envelope", "expected_error"), [
    ({"promptFeedback": {"blockReason": "SAFETY", "blockReasonMessage": "private response"}}, ModelRefusalError),
    ({"candidates": [{"finishReason": "SAFETY"}]}, ModelRefusalError),
    ({"candidates": [{"finishReason": "MAX_TOKENS"}]}, ModelOutputError),
    ({"candidates": []}, ModelOutputError),
    (completion({"transcript": 12}), ModelOutputError),
    (completion({"transcript": "a", "other": "private response"}), ModelOutputError),
])
def test_unusable_responses_are_reported_with_sanitized_errors(monkeypatch, provider, envelope, expected_error):
    mock_gemini_response(monkeypatch, envelope)

    with pytest.raises(expected_error) as caught:
        provider.transcribe([MediaPart("image/png", "QQ==")])

    assert type(caught.value) is expected_error
    assert "private response" not in str(caught.value)


def test_transport_errors_do_not_read_the_error_body_or_follow_redirects(monkeypatch, provider):
    response = io.BytesIO(b"private response")
    read = Mock(side_effect=AssertionError("The error body must not be read"))
    response.read = read
    redirect = HTTPError("https://generativelanguage.googleapis.com", 307, "private reason", {}, response)
    open_request = Mock(side_effect=redirect)
    monkeypatch.setattr(gemini._OPENER, "open", open_request)

    with pytest.raises(ProviderError, match=r"^Gemini returned HTTP 307\.$"):
        provider.complete([])

    open_request.assert_called_once()
    read.assert_not_called()
    assert response.closed
    no_redirect = next(handler for handler in gemini._OPENER.handlers if isinstance(handler, gemini._NoRedirects))
    assert no_redirect.redirect_request(None, None, 307, None, None, "https://example.invalid") is None


def test_upstream_failure_logs_allowlisted_reason_only(monkeypatch, provider, caplog):
    body = io.BytesIO(json.dumps({"error": {
        "status": "PERMISSION_DENIED",
        "message": "sensitive upstream detail",
        "details": [{"reason": "API_KEY_SERVICE_BLOCKED"}],
    }}).encode())
    error = HTTPError("https://generativelanguage.googleapis.com", 403, "private reason", {}, body)
    monkeypatch.setattr(gemini._OPENER, "open", Mock(side_effect=error))

    with pytest.raises(ProviderError, match=r"^Gemini returned HTTP 403\.$"):
        provider.complete([])

    assert "HTTP 403, API_KEY_SERVICE_BLOCKED" in caplog.text
    assert "sensitive upstream detail" not in caplog.text
    assert "private reason" not in caplog.text
    assert "test-key" not in caplog.text


@pytest.mark.parametrize("model", ["", "../private", "gemini?param=unexpected", "models/test/extra"])
def test_model_path_is_validated(model):
    with pytest.raises(ProviderConfigurationError, match="GEMINI_MODEL"):
        GeminiProvider(api_key="test-key", model=model)


def test_missing_gemini_key_does_not_fall_back_to_other_provider(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setenv("LLM_API_KEY", "other-test-key")
    with pytest.raises(ProviderConfigurationError, match="GEMINI_API_KEY"):
        GeminiProvider.from_env()
