import io
import json
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest

from ai import provider as provider_module
from ai.pipeline import analyze_messages
from ai.provider import (
    ModelOutputError,
    ModelRefusalError,
    OpenAICompatibleProvider,
    ProviderConfigurationError,
    ProviderError,
)
from ai.schemas import Message


@pytest.fixture
def messages():
    return [Message(id="m1", text="Chuyển khoản trước 5 giờ nhé.", speaker="Đối tác")]


@pytest.fixture
def model_output():
    return {
        "timeline": [
            {
                "phase": "payment_request",
                "description": "Người gửi đề nghị chuyển khoản.",
                "action_status": "requested",
                "message_ids": ["m1"],
            }
        ],
        "signals": [
            {
                "kind": "payment_request",
                "explanation": "Người gửi nhắc hạn thanh toán.",
                "message_ids": ["m1"],
            }
        ],
        "needs_more_context": False,
    }


def test_pipeline_validates_wire_values_and_uses_source_evidence(messages, model_output):
    provider = Mock()
    provider.complete.return_value = model_output

    result = analyze_messages(messages, provider)

    provider.complete.assert_called_once_with(tuple(messages))
    assert result.status == "analyzed"
    assert result.timeline[0].action_status == "requested"
    assert result.signals[0].evidence[0].quote == messages[0].text


def test_pipeline_rejects_wrong_types_without_exposing_model_values(messages, model_output):
    provider = Mock()
    provider.complete.return_value = {**model_output, "needs_more_context": "private output"}

    with pytest.raises(ModelOutputError) as error:
        analyze_messages(messages, provider)

    assert "private output" not in str(error.value)
    assert error.value.__suppress_context__


def test_provider_sends_chat_request_and_decodes_the_completion(monkeypatch, messages, model_output):
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_BASE_URL", "https://provider.example/v1/")
    envelope = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(model_output)}}]}
    open_request = Mock(return_value=io.BytesIO(json.dumps(envelope).encode("utf-8")))
    monkeypatch.setattr(provider_module._OPENER, "open", open_request)

    result = analyze_messages(messages, OpenAICompatibleProvider.from_env())

    request = open_request.call_args.args[0]
    payload = json.loads(request.data)
    assert request.full_url == "https://provider.example/v1/chat/completions"
    assert request.get_header("Authorization") == "Bearer test-key"
    assert request.get_method() == "POST"
    assert open_request.call_args.kwargs["timeout"] > 0
    assert payload["model"] == "test-model"
    assert payload["messages"][0]["role"] == "system"
    assert payload["messages"][1]["role"] == "user"
    assert json.loads(payload["messages"][1]["content"]) == {
        "messages": [messages[0].model_dump(exclude_none=True)]
    }
    assert "tools" not in payload
    schema_option = payload["response_format"]["json_schema"]
    assert schema_option["strict"] is True
    assert schema_option["schema"]["additionalProperties"] is False
    assert set(schema_option["schema"]["required"]) == {"timeline", "signals", "needs_more_context"}
    assert result.signals[0].evidence[0].message_id == "m1"


@pytest.mark.parametrize(
    ("envelope", "expected_error"),
    [
        ({"choices": []}, ModelOutputError),
        ({"choices": [{"finish_reason": "stop", "message": {"content": "not JSON"}}]}, ModelOutputError),
        ({"choices": [{"finish_reason": "length", "message": {"content": "{}"}}]}, ModelOutputError),
        (
            {"choices": [{"finish_reason": "stop", "message": {"content": None, "refusal": "private detail"}}]},
            ModelRefusalError,
        ),
        ({"choices": [{"finish_reason": "content_filter", "message": {"content": None}}]}, ModelRefusalError),
    ],
)
def test_provider_distinguishes_invalid_output_and_refusal(monkeypatch, messages, envelope, expected_error):
    open_request = Mock(return_value=io.BytesIO(json.dumps(envelope).encode("utf-8")))
    monkeypatch.setattr(provider_module._OPENER, "open", open_request)

    with pytest.raises(expected_error) as error:
        OpenAICompatibleProvider(api_key="test-key", model="test-model").complete(messages)

    assert type(error.value) is expected_error
    assert "private detail" not in str(error.value)
    assert open_request.call_args.args[0].full_url == "https://api.openai.com/v1/chat/completions"


def test_provider_reports_http_error_without_reading_remote_body(monkeypatch, messages):
    response_body = io.BytesIO(b"private response content")
    remote_error = HTTPError("https://provider.example/v1/chat/completions", 429, "private reason", {}, response_body)
    open_request = Mock(side_effect=remote_error)
    monkeypatch.setattr(provider_module._OPENER, "open", open_request)

    with pytest.raises(ProviderError, match=r"HTTP 429\.") as error:
        OpenAICompatibleProvider(api_key="test-key", model="test-model").complete(messages)

    assert "private" not in str(error.value)
    assert response_body.closed


def test_provider_requires_server_side_configuration(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    with pytest.raises(ProviderConfigurationError, match="LLM_API_KEY"):
        OpenAICompatibleProvider.from_env()
