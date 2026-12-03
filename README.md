# Gotcha!

AI anti-scam companion for Vietnamese users. Think before you pay.

## Gotcha Agent v3

[Product specification](https://app.notion.com/p/428fb05f1e5b814da6fed973c6cd6661)

Describe a situation, review the minimized text and authorize analysis. The Agent shows evidence and sourced patterns, answers questions about the approved case and drafts verification replies you can edit and copy. Confirm your intended payment before comparing a separately entered draft.

**Thử tích hợp** opens a small simulated chat host. The shield opens the same Agent in a side panel or mobile sheet. Each simulated role grants consent from its own view. Pending or revoked consent leaves payment checks available in Limited Mode. Edits to the chat require new grants.

Gotcha offers verification guidance. Use synthetic or anonymized text. Gotcha has no messaging-account access or ability to transfer money.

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

Run `python scripts/smoke_deploy.py BASE_URL` against a configured service. Add `--without-provider` for an isolated container without credentials.

### Reproduce the browser smoke test

From the repository root, start the local FastAPI app with the test provider in one terminal. The browser test uses synthetic messages and a test provider.

```sh
python -c "import uvicorn; from ai.api import create_app; from tests.test_agent import AgentSpy; uvicorn.run(create_app(AgentSpy()), host='127.0.0.1', port=18730)"
```

```sh
playwright-cli open http://127.0.0.1:18730
playwright-cli run-code --filename scripts/smoke_browser.js
```
