FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements-ai.txt ./
RUN python -m pip install --no-cache-dir -r requirements-ai.txt

COPY ai/ ./ai/
COPY frontend/ ./frontend/

USER 10001:10001
EXPOSE 8000

CMD ["sh", "-c", "if [ \"$RENDER_SERVICE_ID\" = srv-dc8f60lg1s2s73e2hgs0 ]; then python -m ai.release_probe; fi; exec python -m uvicorn ai.api:app --host 0.0.0.0 --port \"${PORT:-8000}\""]
