# AI

`ai.pipeline.analyze_messages(messages, provider)` extracts timeline events and risk signals from the submitted conversation. `ai.validation.validate_analysis` drops events or signals that reference a missing message and populates evidence from the original text. A valid ID establishes provenance. The evaluation set checks whether the referenced messages support the signal.

`ai.provider.OpenAICompatibleProvider.from_env()` uses the configured structured-output model. It distinguishes unavailability, invalid responses and refusals. `ai.risk.assess_risk` maps grounded signals to a qualitative risk level and verification steps. `ai.api:app` provides the reference HTTP adapter for both pasted text and structured messages.

Backend integration can import the pipeline and risk functions directly, or invoke the FastAPI endpoint from a server-side route. See the [API contract](../docs/api-contract.md) for field meanings, response examples and HTTP errors.
