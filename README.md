# Gotcha!

AI anti-scam companion — Think before you pay.

**Approved v3 target:** Web-first, integration-ready Embedded AI Agent. See [Product specification v3](docs/product-spec-v3.md) and [Notion source of truth](https://app.notion.com/p/428fb05f1e5b814da6fed973c6cd6661). The current implementation below is the v2 baseline, not a claim that v3 is already shipped.

## Current baseline (v2; v3 implementation pending)

- Gotcha Web: paste an authorized, anonymized Vietnamese conversation or select a synthetic example; consent explicitly before real AI analysis.
- Review contextual signals, evidence, suggested verification steps and sourced similar scam patterns.
- Confirm payment intent and compare a proposed payment using deterministic rules.
- Integration Sandbox: synthetic editable conversation, simulated dual consent, private buyer view, new-recipient prompt and payment checkpoint. Limited Mode does not send chat to AI. No real MoMo integration or transfers.

Warnings are advisory, not proof of fraud. No real payments or messaging-account access. Use synthetic or anonymized data only; do not commit private conversations or credentials.

## Run locally

Use Python 3.11 or later. FastAPI serves the web app and API on the same port.

```sh
python -m pip install -r requirements-ai.txt
python -m uvicorn ai.api:app --env-file .env --host 127.0.0.1 --port 8000
```

Copy `.env.example` to `.env` and set `GEMINI_API_KEY` and `GEMINI_MODEL`. Open [Gotcha!](http://127.0.0.1:8000/) after starting the server. The interactive API reference is at [OpenAPI docs](http://127.0.0.1:8000/docs).

The configured AI provider receives the text you submit for analysis. Use synthetic or anonymized input. Remove account numbers, private identification details, codes and passwords before submitting.

For an OpenAI-compatible configuration, clear the Gemini variables and set `LLM_API_KEY`, `LLM_MODEL` and optionally `LLM_BASE_URL`. The provider must support strict JSON Schema.

## Verify and deploy

```sh
python -m pip install pytest httpx
python -m pytest -q
```

See the [API contract](docs/api-contract.md), the [deployment instructions](backend/README.md), and the [evaluation dataset and commands](data/README.md). `render.yaml` and `Dockerfile` define a single-server deployment. Set secrets in the hosting service's environment settings.

## Technologies and assets

- HTML, CSS and JavaScript for the web UI. Python, FastAPI, Uvicorn, Pydantic and python-dotenv for the API. Pytest and HTTPX for offline tests.
- Google Gemini Developer API for structured text analysis, with an OpenAI-compatible fallback.
- A project-authored synthetic Vietnamese conversation dataset. No transcripts from messaging accounts are bundled.

## Workflow
- `main`: stable release.
- `develop`: integration branch.
- `feat/*`: feature branches from `develop`; open PRs into `develop`.
- `fix/*`: bug fixes; review before merge.

See [Issues](../../issues) and [CONTRIBUTING.md](CONTRIBUTING.md).
