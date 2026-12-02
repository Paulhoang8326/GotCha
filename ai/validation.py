"""Resolve model-provided references against the submitted conversation."""

from collections.abc import Sequence

from .schemas import AnalysisResult, Evidence, Message, RawAnalysis, Signal, TimelineEvent


def validate_analysis(raw: RawAnalysis, messages: Sequence[Message]) -> AnalysisResult:
    """Keep findings with valid source references, using only source text as quotes."""
    sources = {message.id: (index, message.text) for index, message in enumerate(messages)}

    def resolve_evidence(message_ids: list[str]) -> list[Evidence]:
        if not message_ids or any(message_id not in sources for message_id in message_ids):
            return []
        ordered_ids = sorted(set(message_ids), key=lambda message_id: sources[message_id][0])
        return [Evidence(message_id=message_id, quote=sources[message_id][1]) for message_id in ordered_ids]

    timeline: list[TimelineEvent] = []
    for event in raw.timeline:
        evidence = resolve_evidence(event.message_ids)
        if evidence:
            timeline.append(
                TimelineEvent(
                    phase=event.phase,
                    description=event.description,
                    action_status=event.action_status,
                    evidence=evidence,
                )
            )
    timeline.sort(key=lambda event: sources[event.evidence[0].message_id][0])

    signals: list[Signal] = []
    for signal in raw.signals:
        evidence = resolve_evidence(signal.message_ids)
        if evidence:
            signals.append(Signal(kind=signal.kind, explanation=signal.explanation, evidence=evidence))

    rejected_findings = len(timeline) != len(raw.timeline) or len(signals) != len(raw.signals)
    return AnalysisResult(
        status="insufficient_context" if raw.needs_more_context or rejected_findings else "analyzed",
        timeline=timeline,
        signals=signals,
    )
