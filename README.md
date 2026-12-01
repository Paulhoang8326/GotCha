# ScamJourney

AI-powered financial scam prevention assistant.

## MVP
- Paste a text conversation or select a synthetic example.
- Analyze contextual risk signals and cite evidence from the conversation.
- Display a risk timeline and suggested verification steps.

Warnings are advisory, not proof of fraud. No real payments or messaging-account access. Use synthetic or anonymized data only; do not commit private conversations or credentials.

## AI implementation

The AI module analyzes a Vietnamese conversation with a structured-output model. It resolves evidence from the original messages, orders the timeline, and uses deterministic rules to suggest verification steps. The FastAPI adapter at `ai.api:app` implements `POST /analyze` for integration. The frontend is developed separately.

Use Python 3.11 or later.

```sh
python -m pip install -r requirements-ai.txt
python -m uvicorn ai.api:app --env-file .env --host 127.0.0.1 --port 8000
```

Copy `.env.example` to `.env` and set `LLM_API_KEY` and `LLM_MODEL`. The provider must support Chat Completions with strict JSON Schema. `LLM_BASE_URL` defaults to `https://api.openai.com/v1`. Enter server secrets in environment variables on hosted deployments. The API documentation is available at `http://127.0.0.1:8000/docs`.

Use synthetic or anonymized input. The model endpoint configured by the team receives the submitted conversation. Remove account numbers, private identification details, codes and passwords before submitting.

```sh
python -m pip install pytest httpx
python -m pytest -q
```

See the [API contract and example](docs/api-contract.md), the [AI integration notes](ai/README.md), and the [evaluation dataset and commands](data/README.md).

## Technologies and assets

- Python, FastAPI, Uvicorn, Pydantic and python-dotenv for the analysis API. Pytest and HTTPX for offline tests.
- An externally hosted LLM, with the provider and model configured by the team via environment variables.
- A project-authored synthetic Vietnamese conversation dataset. No transcripts from messaging accounts are bundled.

## Workflow
- `main`: stable release.
- `develop`: integration branch.
- `feat/*`: feature branches from `develop`; open PRs into `develop`.
- `fix/*`: bug fixes; review before merge.

See [Issues](../../issues) and [CONTRIBUTING.md](CONTRIBUTING.md).
