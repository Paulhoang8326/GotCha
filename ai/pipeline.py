import json
from collections.abc import Sequence

from .provider import ChatProvider, ModelOutputError
from .schemas import AnalysisResult, Message, RawAnalysis
from .validation import validate_analysis


def analyze_messages(messages: Sequence[Message], provider: ChatProvider, *, context: str = "") -> AnalysisResult:
    """Generate and validate a structured analysis against the original messages."""
    messages = tuple(messages)
    contextual = getattr(provider, "complete_with_context", None)
    output = contextual(messages, context) if context and callable(contextual) else provider.complete(messages)
    try:
        # JSON-mode validation accepts enum wire strings while retaining strict field types.
        raw = RawAnalysis.model_validate_json(json.dumps(output, allow_nan=False), strict=True)
        return validate_analysis(raw, messages)
    except (TypeError, ValueError, RecursionError):
        raise ModelOutputError("The model returned an invalid or unsupported analysis.") from None
