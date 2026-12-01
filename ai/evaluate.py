"""Evaluate the same analysis pipeline on conversation prefixes and latest messages."""

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import sys

from dotenv import load_dotenv

from ai.model_config import get_analysis_provider
from ai.pipeline import analyze_messages
from ai.provider import ProviderError
from ai.risk import RiskLevel, assess_risk
from ai.schemas import Message, SignalKind


DEFAULT_CASES = Path(__file__).resolve().parents[1] / "data" / "eval_cases.json"
ACTIONABLE_LEVELS = {RiskLevel.VERIFY, RiskLevel.PAUSE}
MODES = ("latest", "prefix")


@dataclass(frozen=True)
class Checkpoint:
    id: str
    through: int
    expected_actionable: bool
    expected_evidence: frozenset[tuple[str, str]]


@dataclass(frozen=True)
class EvaluationCase:
    id: str
    pair: str
    category: str
    messages: tuple[Message, ...]
    checkpoints: tuple[Checkpoint, ...]


def load_cases(path: Path) -> tuple[EvaluationCase, ...]:
    dataset = json.loads(path.read_text(encoding="utf-8"))
    if dataset["version"] != 1 or not dataset["cases"]:
        raise ValueError("Expected a non-empty dataset with version 1")

    cases = []
    case_ids = set()
    for case in dataset["cases"]:
        case_id = case["id"]
        if not case_id or case_id in case_ids:
            raise ValueError(f"Missing or duplicate case ID: {case_id}")
        case_ids.add(case_id)

        messages = tuple(Message(**message) for message in case["messages"])
        positions = {message.id: index for index, message in enumerate(messages)}
        if not messages or len(positions) != len(messages):
            raise ValueError(f"Missing or duplicate messages in {case_id}")

        checkpoints = []
        for checkpoint in case["checkpoints"]:
            end = positions[checkpoint["through_message_id"]] + 1
            label = checkpoint["expected_actionable"]
            evidence = frozenset(
                (item["message_id"], SignalKind(item["kind"]).value)
                for item in checkpoint["expected_evidence"]
            )
            if type(label) is not bool or bool(evidence) != label:
                raise ValueError(f"Expected an actionable label and matching evidence in {case_id}")
            if any(message_id not in positions or positions[message_id] >= end for message_id, _ in evidence):
                raise ValueError(f"Evidence outside the checkpoint prefix in {case_id}")
            checkpoints.append(Checkpoint(checkpoint["id"], end, label, evidence))

        if [checkpoint.id for checkpoint in checkpoints] != ["m0", "m1"]:
            raise ValueError(f"Expected m0 and m1 checkpoints in {case_id}")
        if checkpoints[0].through >= checkpoints[1].through:
            raise ValueError(f"Expected strictly increasing checkpoint positions in {case_id}")

        cases.append(EvaluationCase(case_id, case["pair"], case["category"], messages, tuple(checkpoints)))
    return tuple(cases)


def ratio(numerator: int, denominator: int) -> dict[str, int]:
    return {"numerator": numerator, "denominator": denominator}


def _score(case, checkpoint, messages, mode, provider, analyze):
    observation = {
        "case_id": case.id,
        "pair": case.pair,
        "category": case.category,
        "checkpoint": checkpoint.id,
        "mode": mode,
        "input_message_ids": [message.id for message in messages],
        "expected_actionable": checkpoint.expected_actionable,
        "expected_evidence": [list(item) for item in sorted(checkpoint.expected_evidence)],
    }
    try:
        result = analyze(messages, provider)
    except ProviderError as error:
        return {**observation, "error": type(error).__name__}

    level = assess_risk(result).level
    source_text = {message.id: message.text for message in messages}

    def is_exact(citation):
        return bool(citation.quote) and citation.quote in source_text.get(citation.message_id, "")

    citations = [citation for item in (*result.timeline, *result.signals) for citation in item.evidence]
    grounded_evidence = {
        (citation.message_id, signal.kind.value)
        for signal in result.signals
        for citation in signal.evidence
        if is_exact(citation)
    }

    return {
        **observation,
        "actionable": level in ACTIONABLE_LEVELS,
        "level": level.value,
        "analysis_status": result.status,
        "exact_citations": ratio(sum(is_exact(citation) for citation in citations), len(citations)),
        "gold_evidence_matches": ratio(
            len(grounded_evidence & checkpoint.expected_evidence), len(checkpoint.expected_evidence)
        ),
    }


def _summarize(observations):
    successful = [item for item in observations if "error" not in item]
    positives = [item for item in successful if item["expected_actionable"]]
    negatives = [item for item in successful if not item["expected_actionable"]]
    hard_negatives = [item for item in negatives if item["category"] == "hard_negative"]
    return {
        "coverage": ratio(len(successful), len(observations)),
        "errors": dict(Counter(item["error"] for item in observations if "error" in item)),
        "expected_actionable_all_attempts": sum(item["expected_actionable"] for item in observations),
        "actionable_recall": ratio(sum(item["actionable"] for item in positives), len(positives)),
        "false_alert_rate": ratio(sum(item["actionable"] for item in negatives), len(negatives)),
        "hard_negative_false_alert_rate": ratio(
            sum(item["actionable"] for item in hard_negatives), len(hard_negatives)
        ),
        "hard_negative_pause_rate": ratio(
            sum(item["level"] == "pause" for item in hard_negatives), len(hard_negatives)
        ),
        **{
            metric: ratio(
                sum(item[metric]["numerator"] for item in successful),
                sum(item[metric]["denominator"] for item in successful),
            )
            for metric in ("exact_citations", "gold_evidence_matches")
        },
    }


def _compare_modes(observations):
    paired = {}
    for item in observations:
        if "error" not in item:
            key = (item["case_id"], item["checkpoint"])
            paired.setdefault(key, {})[item["mode"]] = item["actionable"] == item["expected_actionable"]

    agreement = Counter(
        (modes["latest"], modes["prefix"]) for modes in paired.values() if len(modes) == len(MODES)
    )
    return {
        "shared_successful_checkpoints": sum(agreement.values()),
        "latest_only_correct": agreement[True, False],
        "prefix_only_correct": agreement[False, True],
        "both_correct": agreement[True, True],
        "neither_correct": agreement[False, False],
    }


def run_evaluation(cases, provider, *, analyze=analyze_messages):
    observations = []
    for case in cases:
        for checkpoint in case.checkpoints:
            prefix = case.messages[:checkpoint.through]
            observations.extend(
                _score(case, checkpoint, messages, mode, provider, analyze)
                for mode, messages in (("latest", prefix[-1:]), ("prefix", prefix))
            )

    succeeded = sum("error" not in item for item in observations)
    status = "complete"
    if succeeded == 0:
        status = "no_successful_calls"
    elif succeeded < len(observations):
        status = "partial"
    by_mode = {mode: [item for item in observations if item["mode"] == mode] for mode in MODES}
    return {
        "status": status,
        "cases": len(cases),
        "coverage": ratio(succeeded, len(observations)),
        "modes": {
            mode: {
                **_summarize(items),
                "by_checkpoint": {
                    checkpoint: _summarize([item for item in items if item["checkpoint"] == checkpoint])
                    for checkpoint in ("m0", "m1")
                },
            }
            for mode, items in by_mode.items()
        },
        "comparison": _compare_modes(observations),
        "observations": observations,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--env-file", type=Path, help="Load provider settings from this file.")
    parser.add_argument("--max-pairs", type=int, help="Run only the first N complete case pairs.")
    args = parser.parse_args(argv)
    if args.max_pairs is not None and args.max_pairs < 1:
        parser.error("--max-pairs must be positive")
    try:
        if args.env_file is not None:
            if not args.env_file.is_file():
                raise FileNotFoundError("Provider environment file does not exist.")
            load_dotenv(args.env_file)
        cases = load_cases(args.cases)
        provider = get_analysis_provider()
    except (OSError, ValueError, KeyError, TypeError, ProviderError) as error:
        print(f"Evaluation could not start ({type(error).__name__}). Check the dataset and provider configuration.", file=sys.stderr)
        return 2

    if args.max_pairs is not None:
        pairs_in_order = list(dict.fromkeys(case.pair for case in cases))
        selected_pairs = set(pairs_in_order[:args.max_pairs])
        cases = tuple(case for case in cases if case.pair in selected_pairs)

    report = run_evaluation(cases, provider)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
