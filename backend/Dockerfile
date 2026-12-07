# Backend API image. Build context is the repo root (see docker-compose.yml),
# so later the image can also include the shared ai/ package.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv

# Install dependencies first: this layer is cached until requirements.txt changes.
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ backend/
# The shared AI package (ai/llm.py, later the policy search and the agent); PYTHONPATH makes `import ai` work.
COPY ai/ ai/
ENV PYTHONPATH=/srv

# Don't run the app as root inside the container.
RUN useradd --create-home appuser
USER appuser

WORKDIR /srv/backend
EXPOSE 8000
# Apply database migrations first (Alembic skips ones already applied), then seed demo data
# (only when SEED_DEMO_DATA=true; safe to repeat), then start the API.
# `exec` makes uvicorn the main process, so `docker compose stop` shuts it down cleanly.
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
