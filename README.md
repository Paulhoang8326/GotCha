# ScamJourney

AI-powered financial scam prevention assistant.

## MVP
- Paste a text conversation or select a synthetic example.
- Analyze contextual risk signals and cite evidence from the conversation.
- Display a risk timeline and suggested verification steps.

Warnings are advisory, not proof of fraud. No real payments or messaging-account access. Use synthetic or anonymized data only; do not commit private conversations or credentials.

## Proposed stack
Next.js + Tailwind CSS, FastAPI + Pydantic, LLM structured outputs and a deterministic risk engine.

## Workflow
- `main`: stable release.
- `develop`: integration branch.
- `feat/*`: feature branches from `develop`; open PRs into `develop`.
- `fix/*`: bug fixes; review before merge.

See [Issues](../../issues) and [CONTRIBUTING.md](CONTRIBUTING.md).

Implementation is pending. Setup and run instructions will be added with the application scaffold.
