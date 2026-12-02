# ScamJourney

AI-powered financial scam prevention assistant.

## MVP

- Paste a Vietnamese conversation or select a synthetic example.
- Upload up to four PNG, JPEG or WebP screenshots, or one PDF, TXT, CSV or JSON file. Review and edit the transcript before analysis.
- Review contextual signals, a timeline with source messages and suggested verification steps.

Warnings are advisory, not proof of fraud. No real payments or messaging-account access. Use synthetic or anonymized data only; do not commit private conversations or credentials.

## Run locally

Use Python 3.11 or later. FastAPI serves the web app and API on the same port.

```sh
python -m pip install -r requirements-ai.txt
python -m uvicorn ai.api:app --env-file .env --host 127.0.0.1 --port 8000
```

Copy `.env.example` to `.env` and set `GEMINI_API_KEY` and `GEMINI_MODEL`. Open [ScamJourney](http://127.0.0.1:8000/) after starting the server. The interactive API reference is at [OpenAPI docs](http://127.0.0.1:8000/docs).

Gemini receives images and PDFs during transcription and receives the text the user submits for analysis. The server parses TXT, CSV and JSON locally. Use synthetic or anonymized input. Remove account numbers, private identification details, codes and passwords before uploading or submitting.

For an OpenAI-compatible text-only configuration, clear the Gemini variables and set `LLM_API_KEY`, `LLM_MODEL` and optionally `LLM_BASE_URL`. The provider must support strict JSON Schema. Image and PDF transcription uses Gemini.

## Verify and deploy

```sh
python -m pip install pytest httpx
python -m pytest -q
```

See the [API contract](docs/api-contract.md), the [deployment instructions](backend/README.md), and the [evaluation dataset and commands](data/README.md). `render.yaml` and `Dockerfile` define a single-server deployment. Set secrets in the hosting service's environment settings.

## Technologies and assets

- HTML, CSS and JavaScript for the web UI. Python, FastAPI, Uvicorn, Pydantic and python-dotenv for the API. Pytest and HTTPX for offline tests.
- Google Gemini Developer API for structured analysis and visual transcription, with an OpenAI-compatible text fallback.
- A project-authored synthetic Vietnamese conversation dataset. No transcripts from messaging accounts are bundled.

## Workflow
- `main`: stable release.
- `develop`: integration branch.
- `feat/*`: feature branches from `develop`; open PRs into `develop`.
- `fix/*`: bug fixes; review before merge.

See [Issues](../../issues) and [CONTRIBUTING.md](CONTRIBUTING.md).
