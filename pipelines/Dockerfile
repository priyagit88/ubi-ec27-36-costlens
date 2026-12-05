# Pipeline image: generator + Bronze/Silver/DQ/Gold/anomalies (decisions.md D-032).
# Build context is the repo root (see docker-compose.yml), so the code is copied as the `pipelines` package.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIPELINE_STORAGE=local \
    DATA_ROOT=/data

WORKDIR /srv

# Install dependencies first: this layer is cached until requirements.txt changes.
COPY pipelines/requirements.txt pipelines/requirements.txt
RUN pip install --no-cache-dir -r pipelines/requirements.txt

COPY pipelines/ pipelines/

# Don't run as root. /data is created and owned by appuser so it is writable even without a mount.
RUN useradd --create-home appuser && mkdir /data && chown appuser /data
USER appuser

# One-shot job: generate the seeded data, run every stage, exit 0 (success) or 1 (failure).
CMD ["python", "-m", "pipelines.run_pipeline", "--generate"]
