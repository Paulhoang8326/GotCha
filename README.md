# Gotcha!

AI-powered financial scam prevention assistant.

## MVP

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

Choose **Hội thoại** to review and authorize text analysis, **Thanh toán** to confirm an intention and compare a separate draft, or **Sandbox mô phỏng** to try a private buyer check. In the sandbox, grant each role’s permission from its own preview, then return to the buyer. Editing the conversation requires new grants. Switching to the seller clears private results.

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

From the repository root, start the local FastAPI app with the test provider in one terminal. The browser test uses synthetic messages and saves full-page screenshots under `docs/screenshots/`.

```sh
python -c "import uvicorn; from ai.api import create_app; from tests.test_knowledge import ContextSpy; uvicorn.run(create_app(ContextSpy()), host='127.0.0.1', port=18728)"
```

```sh
playwright-cli open http://127.0.0.1:18728
playwright-cli run-code --filename scripts/smoke_browser.js
```
