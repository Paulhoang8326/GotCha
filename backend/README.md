# Backend

FastAPI serves the ScamJourney web UI and the analysis API from one process. Run the commands below from the repository root. The [API contract](../docs/api-contract.md) describes request and response fields.

## Run locally

Set `GEMINI_API_KEY` and `GEMINI_MODEL` in a gitignored `.env` file. Use a Gemini model available to your project that supports structured JSON output.

```sh
python -m pip install -r requirements-ai.txt
python -m uvicorn ai.api:app --env-file .env --host 127.0.0.1 --port 8000
```

Open the web UI at `http://127.0.0.1:8000/`. For a container build, run the following commands with Docker.

```sh
docker build -t scamjourney .
docker run --rm --env-file .env -p 127.0.0.1:8000:8000 scamjourney
```

The container listens on port `8000` by default. Set `PORT` at runtime to use a different container port. Keep the API key in the server environment.

## Deploy on Render

Create a Blueprint from the repository branch you want to deploy. The root `render.yaml` provisions one Python web service and reads `PORT` at startup. Enter `GEMINI_API_KEY` and `GEMINI_MODEL` in the Render Dashboard. The Blueprint asks for these values at creation. For an existing service, set them on its Environment page. Automatic deploys are disabled so the submitted release can stay fixed. [Blueprint reference](https://render.com/docs/blueprint-spec) · [Render environment variables](https://render.com/docs/configure-environment-variables)

After deployment, open the public `/` page and check that `GET /health` returns HTTP 200. Analyze a fresh synthetic Vietnamese transcript to check that the model returns a result with timeline evidence and verification steps. The health route checks the web process. The analysis request checks the model configuration.
