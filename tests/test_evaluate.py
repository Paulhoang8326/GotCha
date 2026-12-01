import json

import pytest

from ai.evaluate import DEFAULT_CASES, load_cases, main, run_evaluation
from ai.provider import ModelOutputError, OpenAICompatibleProvider, ProviderError
from ai.schemas import AnalysisResult, Evidence, Signal, SignalKind


class RecordingProvider:
    def __init__(self):
        self.calls = []

    def complete(self, messages):
        message_ids = [message.id for message in messages]
        self.calls.append(message_ids)
        signals = []
        if "msg3" in message_ids:
            signals = [
                {
                    "kind": kind,
                    "explanation": "Có yêu cầu tiền giữ chỗ và thúc ép thời gian.",
                    "message_ids": ["msg3"],
                }
                for kind in ("payment_request", "urgency")
            ]
        return {"signals": signals, "timeline": [], "needs_more_context": False}


def test_heldout_dataset_contains_risk_hard_negatives_and_ambiguous_pairs():
    cases = load_cases(DEFAULT_CASES)
    assert len(cases) >= 12
    assert {case.category for case in cases} == {"contextual_risk", "hard_negative", "ambiguous"}
    assert any(case.checkpoints[0].expected_actionable for case in cases)

    pairs = {}
    for case in cases:
        pairs.setdefault(case.pair, []).append(case)
    for pair in pairs.values():
        assert len(pair) == 2
    assert any(
        first.messages[-1].text == second.messages[-1].text
        and first.checkpoints[-1].expected_actionable != second.checkpoints[-1].expected_actionable
        for first, second in pairs.values()
    )


def test_checkpoint_rejects_evidence_from_future_messages(tmp_path):
    dataset = json.loads(DEFAULT_CASES.read_text(encoding="utf-8"))
    case = dataset["cases"][0]
    case["checkpoints"][0].update(
        expected_actionable=True,
        expected_evidence=[{"message_id": "msg3", "kind": "payment_request"}],
    )
    invalid_path = tmp_path / "invalid.json"
    invalid_path.write_text(json.dumps(dataset), encoding="utf-8")

    with pytest.raises(ValueError, match="outside the checkpoint prefix"):
        load_cases(invalid_path)


def test_latest_and_prefix_use_same_provider_and_counts_match_checkpoints():
    provider = RecordingProvider()
    report = run_evaluation(load_cases(DEFAULT_CASES)[:1], provider)

    assert provider.calls == [["msg2"], ["msg1", "msg2"], ["msg4"], ["msg1", "msg2", "msg3", "msg4"]]
    assert report["status"] == "complete"
    assert report["coverage"] == {"numerator": 4, "denominator": 4}
    assert report["modes"]["latest"]["actionable_recall"] == {"numerator": 0, "denominator": 1}
    prefix = report["modes"]["prefix"]
    assert prefix["actionable_recall"] == {"numerator": 1, "denominator": 1}
    assert prefix["by_checkpoint"]["m0"]["false_alert_rate"] == {"numerator": 0, "denominator": 1}
    assert prefix["by_checkpoint"]["m1"]["exact_citations"] == {"numerator": 2, "denominator": 2}
    assert prefix["by_checkpoint"]["m1"]["gold_evidence_matches"] == {"numerator": 2, "denominator": 2}
    assert report["comparison"]["shared_successful_checkpoints"] == 2
    assert report["comparison"]["prefix_only_correct"] == 1


def test_exact_quotes_and_gold_cues_have_distinct_denominators():
    def analyze(messages, provider):
        if len(messages) < 4:
            return AnalysisResult(status="insufficient_context", signals=[], timeline=[])
        return AnalysisResult(
            status="analyzed",
            timeline=[],
            signals=[
                Signal(
                    kind=SignalKind.URGENCY,
                    explanation="Thúc ép thời gian.",
                    evidence=[Evidence(message_id="msg3", quote="ngay khi mình chưa được xem phòng")],
                ),
                Signal(
                    kind=SignalKind.PAYMENT_REQUEST,
                    explanation="Yêu cầu thanh toán.",
                    evidence=[Evidence(message_id="msg3", quote="Trích dẫn không tồn tại")],
                ),
                Signal(
                    kind=SignalKind.RECIPIENT_CHANGE,
                    explanation="Thông tin đề nghị.",
                    evidence=[Evidence(message_id="msg4", quote="có nên chuyển khoản")],
                ),
            ],
        )

    report = run_evaluation(load_cases(DEFAULT_CASES)[:1], object(), analyze=analyze)
    prefix = report["modes"]["prefix"]
    assert prefix["exact_citations"] == {"numerator": 2, "denominator": 3}
    assert prefix["gold_evidence_matches"] == {"numerator": 1, "denominator": 2}


def test_partial_provider_failures_are_counted_outside_prediction_denominators():
    class PartiallyFailingProvider(RecordingProvider):
        def complete(self, messages):
            if len(messages) == 1 and messages[0].id == "msg4":
                raise ModelOutputError("detail that should not be printed")
            return super().complete(messages)

    report = run_evaluation(load_cases(DEFAULT_CASES)[:1], PartiallyFailingProvider())
    assert report["status"] == "partial"
    assert report["coverage"] == {"numerator": 3, "denominator": 4}
    latest = report["modes"]["latest"]
    assert latest["errors"] == {"ModelOutputError": 1}
    assert latest["expected_actionable_all_attempts"] == 1
    assert latest["actionable_recall"] == {"numerator": 0, "denominator": 0}
    assert report["comparison"]["shared_successful_checkpoints"] == 1
    assert "detail that should not be printed" not in json.dumps(report)


def test_cli_exits_with_failure_when_all_provider_calls_fail(monkeypatch, capsys):
    class FailingProvider:
        def complete(self, messages):
            raise ProviderError("detail that should not be printed")

    monkeypatch.setattr(OpenAICompatibleProvider, "from_env", FailingProvider)
    assert main([]) == 1

    stdout = capsys.readouterr().out
    report = json.loads(stdout)
    assert report["status"] == "no_successful_calls"
    assert report["coverage"]["numerator"] == 0
    assert report["coverage"]["denominator"] > 0
    assert report["comparison"]["shared_successful_checkpoints"] == 0
    assert "detail that should not be printed" not in stdout


def test_cli_max_pairs_keeps_both_cases_and_all_checkpoints(monkeypatch, capsys):
    monkeypatch.setattr(OpenAICompatibleProvider, "from_env", RecordingProvider)
    assert main(["--max-pairs", "2"]) == 0

    report = json.loads(capsys.readouterr().out)
    assert report["cases"] == 4
    assert report["coverage"] == {"numerator": 16, "denominator": 16}
    assert len({item["pair"] for item in report["observations"]}) == 2
